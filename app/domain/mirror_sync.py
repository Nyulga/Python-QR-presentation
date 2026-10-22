"""Synchronisation controlee vers une base SQL miroir.

La base miroir sert a exposer uniquement des donnees choisies par un
superadmin. Les tables cibles sont prefixees `mirror_` et ne contiennent ni
mots de passe, ni sessions, ni logs internes complets.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.logging import record_system_event
from app.core.security import normalize_serial
from app.domain.constants import PUBLIC_MIRROR_STATUSES
from app.domain.public_assets import build_mirror_engine
from app.domain.repositories import (
    DEFAULT_REFERENCE_PUBLICATION,
    AppSettingRepository,
    ClientRepository,
    CommercialReferencePublicationRepository,
    NameplateRepository,
    ProductFieldRepository,
)
from app.domain.repositories.nameplate import NAMEPLATE_SPECS_FIELD_KEY
from app.domain.repositories.reference_publication import (
    SURFACE_BUNDLE,
    SURFACE_PRODUCT_SHEET,
)
from app.domain.repositories.app_setting_mirror_sync import (
    RMA_PUBLIC_COMMENT_AUTHOR_LABEL,
    RMA_PUBLIC_FIELDS,
)
from app.domain.rma.constants import (
    VISIBILITY_CUSTOMER,
    resolution_label,
    status_label,
)
from app.domain.services import build_public_token_url


class MirrorSyncService:
    """Copie par lots avec liste blanche stricte de jeux de donnees."""

    PUBLIC_FIELDS: dict[str, dict[str, Any]] = {
        "serial": {
            "label": "Numero de serie",
            "source": "Serial_Number.serial",
            "sample": "AA0001",
            "required": True,
        },
        "product_family": {
            "label": "Produit",
            "source": "product_families.name",
            "sample": "Muza",
        },
        "sous_ensemble": {
            "label": "Sous-ensemble",
            "source": "sous_ensemble_produit.nom",
            "sample": "Caisson Muza",
        },
        "statut": {
            "label": "Statut",
            "source": "Serial_Number.statut",
            "sample": "Stock",
        },
        "client": {
            "label": "Client",
            "source": "Serial_Number.client",
            "sample": "Client exemple",
        },
        "date_fab": {
            "label": "Date fabrication",
            "source": "Serial_Number.date_fab",
            "sample": "2026-06-05",
        },
        "commentaire": {
            "label": "Commentaire interne",
            "source": "Serial_Number.commentaire",
            "sample": "Commentaire masque par defaut",
            "sensitive": True,
        },
        "created_at": {
            "label": "Cree le",
            "source": "Serial_Number.created_at",
            "sample": "2026-06-05 08:30",
        },
        "updated_at": {
            "label": "Mis a jour le",
            "source": "Serial_Number.updated_at",
            "sample": "2026-06-05 09:15",
        },
        "quality_resultat": {
            "label": "Resultat controle qualite",
            "source": "controles_qualite.resultat",
            "sample": "Controle OK",
        },
        "quality_progress": {
            "label": "Avancement controle qualite",
            "source": "controles_qualite.completed_steps / total_steps",
            "sample": "3 / 3 etapes",
        },
        "quality_updated_at": {
            "label": "Date controle qualite",
            "source": "controles_qualite.updated_at",
            "sample": "2026-06-05 09:20",
        },
    }
    PUBLIC_BUNDLE_FIELDS: dict[str, dict[str, Any]] = {
        "product_serial": {
            "label": "Numero de serie",
            "source": "bundle_items.product_serial",
            "required": True,
        },
        "product_family": {
            "label": "Produit",
            "source": "product_families.name",
        },
        "sous_ensemble": {
            "label": "Sous-ensemble",
            "source": "sous_ensemble_produit.nom / Serial_Number.produit",
        },
        # Lot P3b : identité de la RÉFÉRENCE du membre — mêmes sources que la
        # fiche produit publique. Post-0025 : absentes de toute politique migrée,
        # publiées uniquement par cochage explicite (bloc identité, opt-in).
        "reference_code": {
            "label": "Référence",
            "source": "product_references.code",
        },
        "reference_designation": {
            "label": "Désignation",
            "source": "product_references.designation",
        },
        "ordre_fabrication": {
            "label": "Ordre de fabrication",
            "source": "Serial_Number.ordre_fabrication",
        },
        "statut": {
            "label": "Statut",
            "source": "Serial_Number.statut",
        },
        "emplacement": {
            "label": "Emplacement",
            "source": "Serial_Number.emplacement",
        },
        "client": {
            "label": "Client",
            "source": "Serial_Number.client",
        },
        "date_fab": {
            "label": "Date fabrication",
            "source": "Serial_Number.date_fab",
        },
        "quality_resultat": {
            "label": "Resultat QC",
            "source": "controles_qualite.resultat",
        },
        "quality_progress": {
            "label": "Avancement QC",
            "source": "controles_qualite.completed_steps / total_steps",
        },
        "quality_updated_at": {
            "label": "Date QC",
            "source": "controles_qualite.updated_at",
        },
        "commentaire": {
            "label": "Commentaire interne",
            "source": "Serial_Number.commentaire",
            "sensitive": True,
        },
    }
    # Liste blanche des colonnes de bon de livraison publiées au miroir (Lot 3).
    # ``scope`` = « header » (en-tête du bon) ou « line » (colonne par produit).
    # Le n° de BL (``serial``) est TOUJOURS publié (identité du document, figure
    # sur le papier du client) : structurel, il n'est pas une colonne cochable.
    # Les colonnes logistiques DYNAMIQUES du snapshot sont gérées à part (par id
    # de champ, cf. ``delivery_note_custom_field_ids``). OPT-IN : liste blanche
    # entièrement vide (aucune de ces colonnes + aucun champ logistique) = aucune
    # publication BL (cf. ``_sync_public_delivery_notes``).
    PUBLIC_DELIVERY_NOTE_FIELDS: dict[str, dict[str, Any]] = {
        "order_number": {
            "label": "Numero de commande",
            "source": "delivery_notes.order_number",
            "scope": "header",
        },
        "date": {
            "label": "Date du bon",
            "source": "delivery_notes.created_at",
            "scope": "header",
        },
        "product_count": {
            "label": "Nombre de produits",
            "source": "delivery_notes.product_count",
            "scope": "header",
        },
        "bundle_count": {
            "label": "Nombre de bundles",
            "source": "delivery_notes.bundle_count",
            "scope": "header",
        },
        "product_family": {
            "label": "Produit",
            "source": "snapshot.rows[].product_family",
            "scope": "line",
        },
        "sous_ensemble": {
            "label": "Sous-ensemble",
            "source": "snapshot.rows[].sous_ensemble",
            "scope": "line",
        },
        "reference_code": {
            "label": "Reference",
            "source": "snapshot.rows[].reference_code",
            "scope": "line",
        },
        "reference_designation": {
            "label": "Designation",
            "source": "snapshot.rows[].reference_designation",
            "scope": "line",
        },
    }

    LEGACY_MIRROR_TABLES = (
        "mirror_product_custom_field_values",
        "mirror_product_custom_fields",
        "mirror_quality_summary",
        "mirror_serial_numbers",
        "mirror_sous_ensemble_produit",
        "mirror_product_families",
    )

    DATASETS: dict[str, dict[str, str]] = {
        "public_product_sheet": {
            "label": "Fiche publique produit",
            "description": "Copie uniquement les champs publics selectionnes.",
        },
    }
    def __init__(self, source_db: Session, settings: Settings) -> None:
        self.source_db = source_db
        self.settings = settings
        # Couples (série, client) réels des produits publiés au dernier ``run``
        # réussi — consommés par l'auto-grant portail (mission « rattachement »).
        self._published_products: list[dict[str, str]] = []

    @classmethod
    def clean_datasets(cls, datasets: list[str]) -> list[str]:
        clean: list[str] = []
        for value in datasets:
            dataset = str(value or "").strip()
            if dataset in cls.DATASETS and dataset not in clean:
                clean.append(dataset)
        return clean

    @classmethod
    def clean_public_fields(cls, fields: list[str]) -> list[str]:
        """Filtre les champs de fiche publique à synchroniser.

        F7 — un champ marqué ``sensitive`` (ex. ``commentaire`` interne) n'est
        JAMAIS publié, même si un superadmin l'a sélectionné dans les réglages :
        l'exclusion est imposée ici, **côté serveur** (pas seulement masquée à
        l'interface). Pour interdire un autre champ, le marquer ``sensitive``.
        """
        clean: list[str] = []
        for value in fields:
            field = str(value or "").strip()
            if (
                field in cls.PUBLIC_FIELDS
                and not cls.PUBLIC_FIELDS[field].get("sensitive")
                and field not in clean
            ):
                clean.append(field)
        if "serial" not in clean:
            clean.insert(0, "serial")
        return clean

    @classmethod
    def clean_public_bundle_fields(cls, fields: list[str]) -> list[str]:
        """Filtre les champs de bundle public à synchroniser.

        F7 — même règle que ``clean_public_fields`` : un champ ``sensitive``
        (ex. ``commentaire``) est exclu côté serveur, quel que soit le réglage.
        """
        clean: list[str] = []
        for value in fields:
            field = str(value or "").strip()
            if (
                field in cls.PUBLIC_BUNDLE_FIELDS
                and not cls.PUBLIC_BUNDLE_FIELDS[field].get("sensitive")
                and field not in clean
            ):
                clean.append(field)
        if "product_serial" not in clean:
            clean.insert(0, "product_serial")
        return clean

    @classmethod
    def clean_public_delivery_note_fields(cls, fields: list[str]) -> list[str]:
        """Filtre les colonnes de bon de livraison à publier (Lot 3).

        OPT-IN strict : contrairement aux fiches/bundles, AUCUNE clé n'est
        forcée — une liste vide reste vide (le n° de BL est publié
        structurellement par la synchro, pas via cette liste blanche). Un champ
        ``sensitive`` (aucun aujourd'hui) resterait exclu côté serveur, comme
        pour ``clean_public_fields``.
        """
        clean: list[str] = []
        for value in fields:
            field = str(value or "").strip()
            if (
                field in cls.PUBLIC_DELIVERY_NOTE_FIELDS
                and not cls.PUBLIC_DELIVERY_NOTE_FIELDS[field].get("sensitive")
                and field not in clean
            ):
                clean.append(field)
        return clean

    @staticmethod
    def _parse_delivery_note_snapshot(rows_json: Any) -> dict[str, list[Any]]:
        """Parse défensif du snapshot ``rows_json`` d'un bon de livraison.

        Retourne toujours ``{"fields", "rows", "bundles"}`` (listes), même sur un
        JSON corrompu — la synchro ne doit jamais planter sur une donnée source.
        """
        try:
            data = json.loads(str(rows_json or "{}"))
        except (ValueError, TypeError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        return {
            "fields": data["fields"] if isinstance(data.get("fields"), list) else [],
            "rows": data["rows"] if isinstance(data.get("rows"), list) else [],
            "bundles": data["bundles"] if isinstance(data.get("bundles"), list) else [],
        }

    def clean_custom_field_ids(self, custom_field_ids: Sequence[str | int]) -> list[int]:
        allowed = {
            int(row["id"])
            for row in self._rows(
                """
                SELECT id
                FROM product_custom_fields
                WHERE is_active = 1
                """
            )
        }
        clean: list[int] = []
        for value in custom_field_ids:
            try:
                field_id = int(value)
            except (TypeError, ValueError):
                field_id = 0
            if field_id in allowed and field_id not in clean:
                clean.append(field_id)
        return clean

    def run_configured(self) -> dict[str, Any]:
        config = AppSettingRepository(self.source_db).mirror_sync_settings()
        if not config.get("enabled"):
            return {"status": "skipped", "message": "Synchronisation miroir desactivee.", "counts": {}}
        return self.run(["public_product_sheet"])

    def run(self, datasets: list[str]) -> dict[str, Any]:
        selected = self.clean_datasets(datasets)
        if not selected:
            return {"status": "error", "message": "Aucun jeu de donnees autorise selectionne.", "counts": {}}
        if not self.settings.mirror_database_url:
            return {
                "status": "error",
                "message": "Base miroir non configuree dans les variables .env.",
                "counts": {},
            }

        engine = self._target_engine()
        counts: dict[str, int] = {}
        # Point d'accroche post-succès (mission « rattachement portail ») : les
        # couples (série, client) RÉELS des produits publiés, pour que l'auto-
        # grant portail pose les droits manquants. Le client est celui du
        # produit (Serial_Number.client), pas la valeur d'affichage masquée du
        # miroir — l'auto-grant doit rattacher même si « client » n'est pas un
        # champ public. Vide si la synchro échoue (grant conditionné au succès).
        # (Annotation portée par ``__init__`` ; simple réinitialisation ici.)
        self._published_products = []
        try:
            with engine.begin() as target:
                self._clear_legacy_tables(target)
                if "public_product_sheet" in selected:
                    counts["mirror_public_product_sheets"] = self._sync_public_product_sheets(target)
                    counts["mirror_public_bundles"] = self._sync_public_bundles(target)
                    counts["mirror_public_delivery_notes"] = self._sync_public_delivery_notes(target)
                # Consultation client SAV (lot S5) : MÊME passage de synchro, mais
                # HORS du bloc « fiche publique produit » — cette projection est
                # gouvernée par son PROPRE interrupteur (`rma_public_enabled`,
                # éteint par défaut), jamais par le jeu de données produit. C'est
                # ce qui garantit que l'éteindre PURGE les tables SAV à la
                # synchro suivante quoi qu'il arrive par ailleurs.
                counts["mirror_public_rma_cases"] = self._sync_public_rma_cases(target)
        except SQLAlchemyError as exc:
            # Evenement systeme (Lot 7) : echec technique reel (pas un simple defaut
            # de configuration, deja gere plus haut) -> visible dans le journal des bugs.
            record_system_event(
                "mirror",
                f"Synchronisation miroir en echec : {exc.__class__.__name__}",
                metadata={"datasets": selected, "counts": counts},
            )
            return {
                "status": "error",
                "message": f"Synchronisation impossible: {exc.__class__.__name__}",
                "counts": counts,
            }
        finally:
            engine.dispose()

        return {
            "status": "ok",
            "message": "Synchronisation miroir terminee.",
            "counts": counts,
            "published_products": self._published_products,
        }

    def _target_engine(self):
        return build_mirror_engine(self.settings)

    def _rows(self, sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        return [dict(row) for row in self.source_db.execute(text(sql), params or {}).mappings().all()]

    @staticmethod
    def _serial_key(serial: Any) -> str:
        return normalize_serial(serial)

    def _bundle_product_rows(self, serials: list[str]) -> dict[str, dict[str, Any]]:
        serial_keys = list(dict.fromkeys(self._serial_key(serial) for serial in serials if serial))
        if not serial_keys:
            return {}

        products = {
            self._serial_key(row.get("serial")): row
            for row in self._lookup_bundle_products(serial_keys, include_deleted=False)
        }
        missing_keys = [serial for serial in serial_keys if serial not in products]
        if missing_keys:
            products.update(
                {
                    self._serial_key(row.get("serial")): row
                    for row in self._lookup_bundle_products(missing_keys, include_deleted=True)
                }
            )
        return products

    def _lookup_bundle_products(
        self, serial_keys: list[str], *, include_deleted: bool
    ) -> list[dict[str, Any]]:
        """Lignes produit des membres de bundles (par lot de séries normalisées).

        ``product_id``, ``reference_id`` et ``commercial_reference_id`` (lot P3,
        v1.2.0) sont des clés CÔTÉ SOURCE : elles résolvent la politique de
        publication de la référence COMMERCIALE du membre (produit → article →
        commerciale) et ses valeurs de champs personnalisés. Elles ne figurent
        JAMAIS dans le payload public — la construction des items
        (``_sync_public_bundles``) ne recopie que des clés en liste blanche.
        ``reference_code``/``reference_designation`` = identité COMMERCIALE
        (mission v1.2.0 : les surfaces publiques affichent la commerciale).
        """
        if not serial_keys:
            return []
        params = {f"serial_{index}": serial for index, serial in enumerate(serial_keys)}
        placeholders = ", ".join(f":serial_{index}" for index in range(len(serial_keys)))
        deleted_filter = "" if include_deleted else "AND p.deleted_at IS NULL"
        return self._rows(
            f"""
            SELECT
              p.serial,
              p.id AS product_id,
              p.reference_id,
              r.commercial_reference_id,
              p.public_token,
              p.product_family_id,
              f.name AS product_family,
              cr.code AS reference_code,
              cr.designation AS reference_designation,
              p.produit AS product_name,
              COALESCE(c.nom, p.produit) AS sous_ensemble,
              p.statut,
              p.emplacement,
              p.client,
              p.date_fab,
              p.ordre_fabrication,
              p.commentaire,
              q.resultat AS quality_resultat,
              q.completed_steps,
              q.total_steps,
              q.updated_at AS quality_updated_at
            FROM Serial_Number p
            LEFT JOIN product_families f ON f.id = p.product_family_id
            LEFT JOIN sous_ensemble_produit c ON c.id = p.sous_ensemble_id
            LEFT JOIN product_references r ON r.id = p.reference_id
            LEFT JOIN commercial_references cr ON cr.id = r.commercial_reference_id
            LEFT JOIN controles_qualite q
              ON UPPER(TRIM(q.serial)) = UPPER(TRIM(p.serial))
            WHERE UPPER(TRIM(p.serial)) IN ({placeholders})
              {deleted_filter}
            ORDER BY p.id
            """,  # nosec B608 — placeholders = ":serial_N" (SQLAlchemy bound) ; deleted_filter = constante statique
            params,
        )

    @staticmethod
    def _replace_rows(target, table_name: str, columns: list[str], rows: list[dict[str, Any]]) -> int:
        target.execute(text(f"DELETE FROM {table_name}"))  # nosec B608 — table_name issu de LEGACY_MIRROR_TABLES (tuple interne)
        if not rows:
            return 0
        names = ", ".join(columns)
        values = ", ".join(f":{column}" for column in columns)
        target.execute(text(f"INSERT INTO {table_name} ({names}) VALUES ({values})"), rows)  # nosec B608 — même origine ; valeurs = params SQLAlchemy liés
        return len(rows)

    @staticmethod
    def _mirror_table_exists(target, table_name: str) -> bool:
        """La table existe-t-elle dans la base miroir courante ?

        Extrait de ``_clear_legacy_tables`` (même requête, même intention) pour
        être réutilisé par les étapes dont les tables arrivent avec une migration
        miroir plus récente que le code déployé chez un exploitant.
        """
        exists = target.execute(
            text(
                """
                SELECT COUNT(*)
                FROM information_schema.tables
                WHERE table_schema = DATABASE()
                  AND table_name = :table_name
                """
            ),
            {"table_name": table_name},
        ).scalar()
        return bool(int(exists or 0))

    def _clear_legacy_tables(self, target) -> None:
        for table_name in self.LEGACY_MIRROR_TABLES:
            if self._mirror_table_exists(target, table_name):
                target.execute(text(f"DELETE FROM {table_name}"))  # nosec B608 — table_name issu de LEGACY_MIRROR_TABLES (tuple interne)

    def _sync_public_bundles(self, target) -> int:
        app_settings = AppSettingRepository(self.source_db)
        public_settings = app_settings.public_product_sheet_settings()
        # Lot P3 : la liste GLOBALE ``bundle_fields`` ne fait plus autorité —
        # chaque item suit la politique « bundle » de SA référence (repository
        # P1). La clé de réglage et son UI restent en place jusqu'au lot P5.
        # ``bundle_show_order_number`` reste GLOBAL : propriété du DOCUMENT
        # bundle, pas des références (déménagera aussi au P5).
        show_order_number = bool(public_settings.get("bundle_show_order_number", True))
        # Schéma miroir créé par 'mirror-migrate upgrade' (alembic/mirror) :
        # plus aucun DDL ici (mission prod — pas de DDL au runtime).
        bundles = self._rows("SELECT id, serial, public_token, label FROM bundles ORDER BY id")

        # Passe 1 — membres ÉLIGIBLES de chaque bundle (filtre statut), pour
        # connaître toutes les références présentes AVANT de charger leurs
        # politiques en un seul lot de requêtes (pas de N+1).
        eligible_items_by_bundle: dict[int, list[dict[str, Any]]] = {}
        for bundle in bundles:
            bundle_items = self._rows(
                """
                SELECT product_serial
                FROM bundle_items
                WHERE bundle_id = :bundle_id
                ORDER BY id
                """,
                {"bundle_id": int(bundle["id"])},
            )
            product_serials = [str(item.get("product_serial") or "").strip() for item in bundle_items]
            products_by_serial = self._bundle_product_rows(product_serials)
            items = []
            for bundle_item in bundle_items:
                product_serial = str(bundle_item.get("product_serial") or "").strip()
                product_values = products_by_serial.get(self._serial_key(product_serial), {})
                # Filtre d'éligibilité statut (v1.32.0) : un membre n'est publié —
                # et donc sa série (product_serial) exposée sur la page /b/{token} —
                # que si son produit est « Expédié et aval » (PUBLIC_MIRROR_STATUSES).
                # Invariant §3 : aucune série amont d'« Expédié » ne fuit par le
                # canal bundle. Un membre sans produit résolu (dict vide → statut
                # "") ou en statut amont est ignoré ; un bundle dont AUCUN membre
                # n'est éligible reste publié mais sans item (aucune série ne fuit).
                if str(product_values.get("statut") or "") not in PUBLIC_MIRROR_STATUSES:
                    continue
                items.append({"product_serial": product_serial, **product_values})
            eligible_items_by_bundle[int(bundle["id"])] = items

        # Politiques « bundle » de TOUTES les références COMMERCIALES présentes
        # (v1.2.0 : produit → article → commerciale), chargées en une fois
        # (repository commercial, id inconnu → jeu minimal sûr §18 + journal).
        ref_publication = CommercialReferencePublicationRepository(self.source_db)
        reference_ids = {
            int(item["commercial_reference_id"])
            for items in eligible_items_by_bundle.values()
            for item in items
            if item.get("commercial_reference_id")
        }
        policies = ref_publication.allowed_fields_by_reference(reference_ids, SURFACE_BUNDLE)

        safe_mode_fields: set[str] | None = None

        def allowed_fields_of(item: dict[str, Any]) -> set[str]:
            commercial_id = int(item.get("commercial_reference_id") or 0)
            if commercial_id:
                return policies[commercial_id]
            # Membre SANS référence — donc sans commerciale — (§18) : jeu
            # minimal sûr + journal système dédupliqué — l'appel unitaire
            # court-circuite (zéro SQL). JAMAIS le réglage global : il ne fait
            # plus autorité et pourrait sur-publier. Mémoïsé par run : UN
            # événement journalisé, pas un par membre.
            nonlocal safe_mode_fields
            if safe_mode_fields is None:
                safe_mode_fields = ref_publication.allowed_fields(None, SURFACE_BUNDLE)
            return safe_mode_fields

        # §12 — champs personnalisés publiés en bundle (capacité nouvelle) :
        # descripteurs (libellés, ordre ``sort_order`` puis id, actifs seulement)
        # et valeurs chargés UNE fois pour tout le run.
        published_custom_ids: set[int] = set()
        for allowed in policies.values():
            for key in allowed:
                if key.startswith("custom:"):
                    try:
                        published_custom_ids.add(int(key.split(":", 1)[1]))
                    except (TypeError, ValueError):
                        continue
        custom_descriptors = self._bundle_custom_field_descriptors(published_custom_ids)
        member_product_ids = {
            int(item["product_id"])
            for items in eligible_items_by_bundle.values()
            for item in items
            if item.get("product_id")
        }
        custom_values = self._bundle_custom_values(
            member_product_ids, [field_id for field_id, _ in custom_descriptors]
        )

        # Passe 2 — payloads. Un item ne contient QUE les clés autorisées par la
        # politique de SA référence (+ ``public_token``, structurel) : la valeur
        # d'un champ non publié est ABSENTE du payload SQL — le « — » d'une
        # colonne publiée par une AUTRE référence est l'affaire du gabarit.
        rows: list[dict[str, Any]] = []
        for bundle in bundles:
            items = eligible_items_by_bundle.get(int(bundle["id"]), [])
            family_ids = sorted(
                {int(item["product_family_id"]) for item in items if item.get("product_family_id")}
            )
            allowed_by_item = [allowed_fields_of(item) for item in items]
            published_union: set[str] = set().union(*allowed_by_item) if allowed_by_item else set()
            # ``visible_fields`` = UNION ORDONNÉE des champs effectivement
            # publics des références de CE bundle : ordre canonique de
            # ``PUBLIC_BUNDLE_FIELDS``, puis les customs (``sort_order``, id).
            # Un champ publié par AUCUNE référence du bundle n'y figure pas ;
            # ``sensitive`` reste exclu (défense en profondeur — la liste
            # blanche serveur P1 refuse déjà ces clés à l'écriture).
            visible_fields = [
                {
                    "key": field,
                    "label": self.PUBLIC_BUNDLE_FIELDS[field]["label"],
                    "source": self.PUBLIC_BUNDLE_FIELDS[field]["source"],
                    "sensitive": False,
                }
                for field in self.PUBLIC_BUNDLE_FIELDS
                if field in published_union
                and not self.PUBLIC_BUNDLE_FIELDS[field].get("sensitive")
            ]
            visible_fields.extend(
                descriptor
                for field_id, descriptor in custom_descriptors
                if f"custom:{field_id}" in published_union
            )
            public_items: list[dict[str, Any]] = []
            for item, allowed in zip(items, allowed_by_item):
                quality_progress = ""
                if item.get("completed_steps") is not None and item.get("total_steps") is not None:
                    quality_progress = (
                        f"{int(item.get('completed_steps') or 0)} / "
                        f"{int(item.get('total_steps') or 0)} etapes"
                    )
                item_values = {
                    "product_serial": item.get("product_serial") or "",
                    "product_family": item.get("product_family") or item.get("product_name") or "",
                    "sous_ensemble": item.get("sous_ensemble") or item.get("product_name") or "",
                    "reference_code": item.get("reference_code") or "",
                    "reference_designation": item.get("reference_designation") or "",
                    "ordre_fabrication": item.get("ordre_fabrication") or "",
                    "statut": item.get("statut") or "",
                    "emplacement": item.get("emplacement") or "",
                    "client": item.get("client") or "",
                    "date_fab": str(item.get("date_fab") or ""),
                    "quality_resultat": item.get("quality_resultat") or "",
                    "quality_progress": quality_progress,
                    "quality_updated_at": str(item.get("quality_updated_at") or ""),
                    "commentaire": item.get("commentaire") or "",
                }
                public_item = {
                    key: str(item_values.get(key) or "")
                    for key in self.PUBLIC_BUNDLE_FIELDS
                    if key in allowed and not self.PUBLIC_BUNDLE_FIELDS[key].get("sensitive")
                }
                product_id = int(item.get("product_id") or 0)
                for field_id, _descriptor in custom_descriptors:
                    if f"custom:{field_id}" in allowed:
                        public_item[f"custom_{field_id}"] = custom_values.get(
                            (product_id, field_id), ""
                        )
                # Jeton opaque du produit (LOT 4) : transmis systematiquement pour
                # que le gabarit puisse lier vers la fiche publique du membre
                # (/p/{public_token}) sans dependre des colonnes publiées par sa
                # référence. Vide (jamais None) si le produit n'a pas encore ete
                # backfille.
                public_item["public_token"] = str(item.get("public_token") or "")
                public_items.append(public_item)

            payload = {
                "serial": bundle["serial"],
                "label": (bundle.get("label") or "") if show_order_number else "",
                "family_ids": family_ids,
                "visible_fields": visible_fields,
                "items": public_items,
            }
            rows.append(
                {
                    "id": int(bundle["id"]),
                    "serial": bundle["serial"],
                    # LOT 4b : jeton opaque publié dans le miroir (clé de résolution
                    # publique du bundle). Le lien QR encode ce jeton, jamais le BDL.
                    "public_token": bundle.get("public_token"),
                    "label": (bundle.get("label") or None) if show_order_number else None,
                    "payload_json": json.dumps(payload, ensure_ascii=False),
                }
            )
        return self._replace_rows(
            target,
            "mirror_public_bundles",
            ["id", "serial", "public_token", "label", "payload_json"],
            rows,
        )

    def _bundle_custom_field_descriptors(
        self, custom_field_ids: set[int]
    ) -> list[tuple[int, dict[str, Any]]]:
        """Descripteurs des champs personnalisés publiés en bundle (§12, lot P3).

        Patron du chemin produit (``_visible_field_descriptors``) adapté
        LOCALEMENT à la section bundle : champs ACTIFS uniquement, ordre
        ``sort_order`` puis ``id``. Un ``custom:<id>`` de politique pointant un
        champ désactivé/supprimé est ignoré (ni colonne, ni valeur).
        """
        if not custom_field_ids:
            return []
        descriptors: list[tuple[int, dict[str, Any]]] = []
        for row in self._rows(
            """
            SELECT id, label
            FROM product_custom_fields
            WHERE is_active = 1
            ORDER BY sort_order, id
            """
        ):
            field_id = int(row["id"])
            if field_id in custom_field_ids:
                descriptors.append(
                    (
                        field_id,
                        {
                            "key": f"custom_{field_id}",
                            "label": row["label"],
                            "source": f"product_custom_field_values.field_id={field_id}",
                            "sensitive": False,
                        },
                    )
                )
        return descriptors

    def _bundle_custom_values(
        self, product_ids: set[int], custom_field_ids: list[int]
    ) -> dict[tuple[int, int], str]:
        """Valeurs des champs personnalisés des membres de bundles, en UNE requête.

        Clé ``(product_id, field_id)``. Contrairement à
        ``_custom_values_for_public_sheet`` (chemin produit), pas de filtre
        ``deleted_at`` : l'éligibilité d'un membre est déjà tranchée par la
        section bundle (rattrapage ``include_deleted`` compris, filtre statut).
        """
        if not product_ids or not custom_field_ids:
            return {}
        field_list = ", ".join(str(int(value)) for value in custom_field_ids)
        product_list = ", ".join(str(int(value)) for value in product_ids)
        rows = self._rows(
            f"""
            SELECT v.product_id, v.field_id, v.value
            FROM product_custom_field_values v
            JOIN product_custom_fields f ON f.id = v.field_id
            WHERE v.field_id IN ({field_list})
              AND v.product_id IN ({product_list})
              AND f.is_active = 1
            """  # nosec B608 — listes construites par str(int(v)) : entiers uniquement
        )
        return {
            (int(row["product_id"]), int(row["field_id"])): self._public_value(row.get("value"))
            for row in rows
        }

    def _sync_public_delivery_notes(self, target) -> int:
        """Publie les bons de livraison au miroir selon la liste blanche BL (Lot 3).

        DELETE+INSERT comme les autres tables miroir (le miroir n'exige pas d'ids
        stables — c'est le PORTAIL qui en dépend, via ``portal_asset_access``).
        La visibilité multi-tenant est DÉRIVÉE à la lecture (``public_mirror``),
        jamais matérialisée : ici on publie TOUS les bons ; chaque ligne porte le
        n° de série produit NORMALISÉ (clé de jointure, jamais affichée).

        OPT-IN : si la liste blanche est entièrement vide (aucune colonne d'en-
        tête/ligne + aucun champ logistique), les deux tables sont vidées et le
        compteur vaut 0 — rien ne fuit sans décision explicite du superadmin.
        """
        app_settings = AppSettingRepository(self.source_db)
        public_settings = app_settings.public_product_sheet_settings()
        note_fields = self.clean_public_delivery_note_fields(
            public_settings.get("delivery_note_fields", [])
        )
        custom_ids = self.clean_custom_field_ids(
            public_settings.get("delivery_note_custom_field_ids", [])
        )
        line_columns_sql = ["delivery_note_id", "normalized_serial", "bundle_serial", "payload_json"]
        header_columns_sql = ["id", "serial", "payload_json"]
        if not note_fields and not custom_ids:
            # Liste blanche vide → publication BL désactivée (tables vidées).
            self._replace_rows(target, "mirror_public_delivery_note_lines", line_columns_sql, [])
            return self._replace_rows(target, "mirror_public_delivery_notes", header_columns_sql, [])

        header_keys = [k for k in note_fields if self.PUBLIC_DELIVERY_NOTE_FIELDS[k]["scope"] == "header"]
        line_keys = [k for k in note_fields if self.PUBLIC_DELIVERY_NOTE_FIELDS[k]["scope"] == "line"]

        # Libellés des champs logistique cochés (colonnes de ligne dynamiques) —
        # requête directe sur la source (jamais le rows_json brut). Un champ
        # devenu inactif n'a pas de libellé ici : il est ignoré (non publié).
        custom_labels: dict[int, str] = {}
        if custom_ids:
            for row in self._rows(
                "SELECT id, label FROM product_custom_fields WHERE is_active = 1"
            ):
                field_id = int(row["id"])
                if field_id in custom_ids:
                    custom_labels[field_id] = str(row.get("label") or "")
        custom_columns = [(fid, custom_labels[fid]) for fid in custom_ids if fid in custom_labels]

        # Descripteurs de colonnes de ligne (ordre + libellés) : publiés dans
        # l'en-tête pour que le Lot 4 rende les colonnes sans deviner les libellés.
        line_columns = [
            {"key": key, "label": self.PUBLIC_DELIVERY_NOTE_FIELDS[key]["label"]}
            for key in line_keys
        ] + [{"key": f"custom_{fid}", "label": label} for fid, label in custom_columns]

        notes = self._rows(
            """
            SELECT id, serial, order_number, product_count, bundle_count,
                   created_at, rows_json
            FROM delivery_notes
            ORDER BY id
            """
        )
        header_rows: list[dict[str, Any]] = []
        line_rows: list[dict[str, Any]] = []
        for note in notes:
            snapshot = self._parse_delivery_note_snapshot(note.get("rows_json"))
            header_value_by_key = {
                "order_number": str(note.get("order_number") or ""),
                "date": str(note.get("created_at") or ""),
                "product_count": str(int(note.get("product_count") or 0)),
                "bundle_count": str(int(note.get("bundle_count") or 0)),
            }
            header_payload = {
                "header_fields": [
                    {
                        "key": key,
                        "label": self.PUBLIC_DELIVERY_NOTE_FIELDS[key]["label"],
                        "value": header_value_by_key.get(key, ""),
                    }
                    for key in header_keys
                ],
                "line_columns": line_columns,
                # Métadonnées des bundles du bon : le Lot 4 filtre à la lecture les
                # bundles dont ≥1 produit est accessible (dérivé de bundle_serial
                # côté lignes). On ne publie QUE le n° de bundle (lien vers la
                # fiche bundle) + le nombre de produits ; PAS le label (= n° de
                # commande), dont l'exposition reste gouvernée par la fiche bundle
                # elle-même (réglage `bundle_show_order_number`) — sinon on
                # contournerait ce réglage ici.
                "bundles": [
                    {
                        "serial": str(bundle.get("serial") or ""),
                        "count": int(bundle.get("count") or 0),
                    }
                    for bundle in snapshot["bundles"]
                    if isinstance(bundle, dict) and str(bundle.get("serial") or "")
                ],
            }
            header_rows.append(
                {
                    "id": int(note["id"]),
                    "serial": str(note.get("serial") or ""),
                    "payload_json": json.dumps(header_payload, ensure_ascii=False),
                }
            )
            for line in snapshot["rows"]:
                if not isinstance(line, dict):
                    continue
                raw_serial = str(line.get("serial") or "").strip()
                if not raw_serial:
                    continue
                raw_values = line.get("values")
                values = raw_values if isinstance(raw_values, dict) else {}
                line_value_by_key = {
                    "product_family": str(line.get("product_family") or ""),
                    "sous_ensemble": str(line.get("sous_ensemble") or ""),
                    "reference_code": str(line.get("reference_code") or ""),
                    "reference_designation": str(line.get("reference_designation") or ""),
                }
                payload_values: dict[str, str] = {
                    key: line_value_by_key.get(key, "") for key in line_keys
                }
                for fid, _label in custom_columns:
                    payload_values[f"custom_{fid}"] = str(values.get(str(fid), "") or "")
                bundle_serial = str(line.get("bundle_serial") or "").strip()
                line_rows.append(
                    {
                        "delivery_note_id": int(note["id"]),
                        # Clé de jointure multi-tenant : NORMALISÉE, jamais affichée.
                        "normalized_serial": self._serial_key(raw_serial),
                        "bundle_serial": bundle_serial or None,
                        "payload_json": json.dumps({"values": payload_values}, ensure_ascii=False),
                    }
                )

        # Lignes d'abord (aucune FK inter-tables au miroir), puis en-têtes : le
        # compteur exposé = nombre de bons publiés.
        self._replace_rows(target, "mirror_public_delivery_note_lines", line_columns_sql, line_rows)
        return self._replace_rows(target, "mirror_public_delivery_notes", header_columns_sql, header_rows)

    # ------------------------------------------------------------------
    # Consultation client SAV par jeton (lot S5)
    # ------------------------------------------------------------------
    # Colonnes miroir (migration 0005). AUCUNE colonne de série produit : le
    # miroir SAV ne doit pas devenir un annuaire de séries interrogeable — les
    # séries éventuellement publiées vivent DANS le ``payload_json``.
    RMA_CASE_COLUMNS = ["public_token", "rma_number", "status", "opened_at", "payload_json"]
    RMA_COMMENT_COLUMNS = ["public_token", "created_at", "author_label", "content"]

    # Champs optionnels portés par le DOSSIER (les autres portent sur ses items).
    RMA_CASE_FIELD_SOURCES = ("received_at", "closed_at", "resolution", "client_name")
    # Champs optionnels portés par les ITEMS : ne déclencher la requête que si
    # au moins l'un d'eux est coché (sinon on ne lit même pas la table).
    RMA_ITEM_FIELD_SOURCES = ("product_serials", "product_designations", "declared_fault")

    def _sync_public_rma_cases(self, target) -> int:
        """Publie les dossiers SAV consultables par jeton au miroir (lot S5).

        DELETE+INSERT comme ses voisines. QUATRE conditions cumulatives pour
        qu'un dossier soit projeté :

        1. ``rma_public_enabled`` est VRAI — sinon on supprime tout et on
           n'insère rien : **éteindre PURGE le miroir** à la synchro suivante
           (l'interrupteur gouverne la COPIE, pas l'affichage) ;
        2. le dossier a un ``public_token`` NON NUL — un jeton révoqué (S4 le
           passe à ``NULL``) fait donc DISPARAÎTRE le dossier du miroir ;
        3. le dossier n'est pas supprimé logiquement — ``rma_cases`` n'a pas de
           marqueur ``deleted_at`` (les dossiers ne se suppriment pas, cf.
           modèle) : condition SANS OBJET ici, notée pour qu'un lot ultérieur
           qui ajouterait la colonne sache qu'il doit la filtrer ;
        4. rien d'autre. AUCUN filtre de statut : un dossier clôturé ou annulé
           DOIT rester consultable — c'est même le moment où le client regarde.
           (Différence assumée avec ``PUBLIC_MIRROR_STATUSES`` côté produits,
           qui répond à un autre besoin.)

        Le ``payload_json`` ne contient QUE les champs de la liste blanche
        effectivement cochés — jamais « on copie tout et on filtre à la
        lecture », qui serait exactement le défaut du 24 juillet.

        MIROIR PAS ENCORE MIGRÉ EN 0005 : cette étape est un NO-OP silencieux.
        Sans cette garde, un déploiement du code 1.40.0 SANS
        ``mirror-migrate upgrade`` ferait échouer la synchro ENTIÈRE (fiches
        produit, bundles et bons de livraison compris) sur un ``ProgrammingError``
        — la publication existante s'arrêterait à cause d'une fonctionnalité qui
        est justement censée être INACTIVE. L'absence des tables signifie « pas
        déployé », et il n'y a alors rien à purger. Le rappel de la migration
        reste porté là où il compte : ces tables sont dans
        ``REQUIRED_MIRROR_TABLES``, donc l'app PUBLIQUE (qui les LIT) refuse de
        démarrer sans elles.
        """
        if not self._mirror_table_exists(target, "mirror_public_rma_cases"):
            return 0
        config = AppSettingRepository(self.source_db).mirror_sync_settings()
        if not config.get("rma_public_enabled"):
            self._replace_rows(target, "mirror_public_rma_comments", self.RMA_COMMENT_COLUMNS, [])
            return self._replace_rows(target, "mirror_public_rma_cases", self.RMA_CASE_COLUMNS, [])

        # Déjà filtrés par la liste blanche EN DUR au chargement des réglages
        # (``clean_rma_public_fields``) : une clé inconnue n'arrive jamais ici.
        fields = {key for key in config.get("rma_public_fields") or [] if key in RMA_PUBLIC_FIELDS}

        # Condition 2 : le jeton est la clé de lecture publique. ``<> ''`` en plus
        # de ``IS NOT NULL`` par prudence (une chaîne vide ne serait pas un jeton
        # valide et rendrait la ligne miroir inatteignable, mais existante).
        cases = self._rows(
            """
            SELECT id, public_token, rma_number, status, opened_at,
                   received_at, closed_at, resolution, client_name
            FROM rma_cases
            WHERE public_token IS NOT NULL AND public_token <> ''
            ORDER BY id
            """
        )
        if not cases:
            self._replace_rows(target, "mirror_public_rma_comments", self.RMA_COMMENT_COLUMNS, [])
            return self._replace_rows(target, "mirror_public_rma_cases", self.RMA_CASE_COLUMNS, [])

        case_ids = [int(case["id"]) for case in cases]
        items_by_case = (
            self._rma_items_by_case(case_ids)
            if fields & set(self.RMA_ITEM_FIELD_SOURCES)
            else {}
        )
        comments_by_case = (
            self._rma_customer_comments_by_case(case_ids) if "comments" in fields else {}
        )

        case_rows: list[dict[str, Any]] = []
        comment_rows: list[dict[str, Any]] = []
        for case in cases:
            token = str(case.get("public_token") or "")
            case_id = int(case["id"])
            # Valeurs des champs optionnels de NIVEAU DOSSIER. Le statut et la
            # résolution sortent en LIBELLÉ FRANÇAIS, jamais en clé technique.
            value_by_key = {
                "received_at": self._public_value(case.get("received_at")),
                "closed_at": self._public_value(case.get("closed_at")),
                "resolution": (
                    resolution_label(str(case.get("resolution")))
                    if case.get("resolution")
                    else ""
                ),
                "client_name": self._public_value(case.get("client_name")),
            }
            payload = {
                "fields": [
                    {
                        "key": key,
                        "label": RMA_PUBLIC_FIELDS[key]["label"],
                        "value": value_by_key[key],
                    }
                    for key in self.RMA_CASE_FIELD_SOURCES
                    if key in fields
                ],
                "items": [
                    item
                    for item in (
                        self._rma_item_payload(raw, fields)
                        for raw in items_by_case.get(case_id, [])
                    )
                    if item
                ],
            }
            case_rows.append(
                {
                    "public_token": token,
                    "rma_number": str(case.get("rma_number") or ""),
                    # Structure : toujours projeté, en libellé FR.
                    "status": status_label(str(case.get("status") or "")),
                    "opened_at": case.get("opened_at"),
                    "payload_json": json.dumps(payload, ensure_ascii=False),
                }
            )
            for comment in comments_by_case.get(case_id, []):
                comment_rows.append(
                    {
                        "public_token": token,
                        "created_at": comment.get("created_at"),
                        # Auteur NEUTRALISÉ : aucun nom d'utilisateur interne ne
                        # franchit la cloison (invariant §4.8).
                        "author_label": RMA_PUBLIC_COMMENT_AUTHOR_LABEL,
                        "content": self._public_value(comment.get("content")),
                    }
                )

        self._replace_rows(
            target, "mirror_public_rma_comments", self.RMA_COMMENT_COLUMNS, comment_rows
        )
        return self._replace_rows(
            target, "mirror_public_rma_cases", self.RMA_CASE_COLUMNS, case_rows
        )

    @staticmethod
    def _rma_item_payload(row: dict[str, Any], fields: set[str]) -> dict[str, str]:
        """Réduit un produit de dossier aux SEULES clés cochées (dict vide sinon).

        Un item dont aucune clé n'est cochée n'est pas publié du tout : mieux
        vaut zéro ligne qu'une ligne vide qui divulguerait le NOMBRE de produits
        d'un dossier sans qu'aucun champ produit n'ait été autorisé.
        """
        payload: dict[str, str] = {}
        if "product_serials" in fields:
            payload["serial"] = str(row.get("serial_normalized") or "")
        if "product_designations" in fields:
            payload["designation"] = str(row.get("designation") or "")
        if "declared_fault" in fields:
            payload["declared_fault"] = str(row.get("declared_fault") or "")
        return payload

    def _rma_items_by_case(self, case_ids: list[int]) -> dict[int, list[dict[str, Any]]]:
        """Produits des dossiers donnés, groupés par dossier (ordre d'ajout).

        Ne SELECT que les trois colonnes potentiellement publiables : diagnostic,
        intervention, résultat, technicien, état esthétique et accessoires ne
        sont même pas lus (exclusion structurelle, pas filtrage a posteriori).
        La désignation vient de la référence COMMERCIALE (surface publique,
        v1.2.0 : produit → article → commerciale), à défaut du libellé produit
        de la fiche.
        """
        if not case_ids:
            return {}
        params = {f"case_{index}": value for index, value in enumerate(case_ids)}
        placeholders = ", ".join(f":{name}" for name in params)
        rows = self._rows(
            f"""
            SELECT i.rma_case_id,
                   i.serial_normalized,
                   i.declared_fault,
                   COALESCE(cr.designation, p.produit) AS designation
            FROM rma_items i
            LEFT JOIN Serial_Number p ON p.id = i.product_id
            LEFT JOIN product_references r ON r.id = p.reference_id
            LEFT JOIN commercial_references cr ON cr.id = r.commercial_reference_id
            WHERE i.rma_case_id IN ({placeholders})
            ORDER BY i.id
            """,  # nosec B608 — placeholders = ":case_N" (paramètres SQLAlchemy liés)
            params,
        )
        grouped: dict[int, list[dict[str, Any]]] = {}
        for row in rows:
            grouped.setdefault(int(row["rma_case_id"]), []).append(row)
        return grouped

    def _rma_customer_comments_by_case(self, case_ids: list[int]) -> dict[int, list[dict[str, Any]]]:
        """Commentaires « Visible par le client » NON supprimés, par dossier.

        DEUX conditions cumulatives pour qu'un commentaire soit lu : sa
        visibilité vaut ``customer`` ET sa case est cochée (vérifié par
        l'appelant, qui n'appelle cette méthode que dans ce cas). Un commentaire
        ``internal`` n'est jamais lu, donc jamais projeté, quelle que soit la
        configuration (invariant §4.4). L'auteur n'est PAS sélectionné : il est
        remplacé par un libellé neutre à l'insertion.
        """
        if not case_ids:
            return {}
        params: dict[str, Any] = {
            f"case_{index}": value for index, value in enumerate(case_ids)
        }
        placeholders = ", ".join(f":{name}" for name in params)
        params["visibility"] = VISIBILITY_CUSTOMER
        rows = self._rows(
            f"""
            SELECT rma_case_id, created_at, content
            FROM rma_comments
            WHERE rma_case_id IN ({placeholders})
              AND visibility = :visibility
              AND deleted_at IS NULL
            ORDER BY id
            """,  # nosec B608 — placeholders = ":case_N" (paramètres SQLAlchemy liés)
            params,
        )
        grouped: dict[int, list[dict[str, Any]]] = {}
        for row in rows:
            grouped.setdefault(int(row["rma_case_id"]), []).append(row)
        return grouped

    @staticmethod
    def _alert_unsynced_mandatory_fields(
        sections: list[dict[str, Any]],
        allowed_fields: set[str],
        reference_code: str = "",
    ) -> None:
        """Alerte mini-Sentry : champ « obligatoire » non publié (D4, §9 lot P2).

        Parcourt les lignes ``field`` marquées ``mandatory`` du gabarit global
        et, pour chaque clé absente de ``allowed_fields`` (donc filtrée à
        l'affichage par ``resolve_sections``), lève UN événement système. Depuis
        le lot P2 l'alerte est PAR RÉFÉRENCE : ``allowed_fields`` vient de la
        politique de publication de ``reference_code`` et le message nomme la
        référence et le champ (``dedup_key`` par couple référence+champ, jamais
        par produit). v1.2.0 : ``reference_code`` est le code COMMERCIAL (la
        politique et la plaque suivent la commerciale — message et ``dedup_key``
        le nomment donc). ``reference_code`` vide = groupe des produits SANS
        référence (publication minimale sûre §18) — format d'événement
        historique conservé. Les lignes ``text`` (identité fabricant) ne sont
        jamais concernées. N'altère aucun affichage : la politique de la
        référence reste l'autorité, ``mandatory`` ne fait qu'alerter ici — la
        confidentialité gagne toujours, la valeur n'est JAMAIS publiée.
        """
        alerted: set[str] = set()
        for sec in sections or []:
            for row in sec.get("rows") or []:
                if row.get("kind") != "field" or not row.get("mandatory"):
                    continue
                key = str(row.get("value") or "")
                if not key or key in allowed_fields or key in alerted:
                    continue
                alerted.add(key)
                if reference_code:
                    message = (
                        f"Champ obligatoire « {key} » interdit par la politique de "
                        f"publication de la référence « {reference_code} » : la "
                        "plaque publique ne l'affichera pas pour ses produits."
                    )
                    metadata = {
                        "field": key,
                        "reference_code": reference_code,
                        "dataset": "public_product_sheet",
                    }
                    dedup_key = f"nameplate_mandatory_unsynced|{reference_code}|{key}"
                else:
                    message = (
                        f"Champ obligatoire « {key} » non publié (produits sans "
                        "référence, publication minimale sûre) : la plaque "
                        "publique ne l'affichera pas."
                    )
                    metadata = {"field": key, "dataset": "public_product_sheet"}
                    dedup_key = f"nameplate_mandatory_unsynced|{key}"
                record_system_event(
                    "system",
                    message,
                    severity="warning",
                    metadata=metadata,
                    dedup_key=dedup_key,
                )

    @classmethod
    def sheet_publication_plan(cls, policy_keys: Sequence[str]) -> dict[str, Any]:
        """Plan de publication d'une fiche produit depuis les clés ``product_sheet``
        de la politique de SA référence (lot P2).

        LE résolveur unique de la gouvernance par référence : consommé par la
        synchro miroir ET par l'aperçu des réglages (§20 — même code, jamais une
        copie). Ne décide rien : traduit une politique (liste de clés) en plan
        d'exécution :

        - ``fields`` : champs produit publiés, ordonnés comme la politique,
          repassés par ``clean_public_fields`` (liste blanche serveur, clés
          ``sensitive`` exclues quoi qu'il arrive, ``serial`` structurel forcé) ;
        - ``custom_ids`` : ids des clés ``custom:<id>`` (ordre politique) — la
          revalidation d'applicabilité à la référence reste à la charge de
          l'appelant (elle demande la base) ;
        - ``publish_reference_code`` / ``publish_reference_designation`` /
          ``publish_sav_contact`` : pseudo-clés de la fiche, gouvernées une à
          une (l'ex-réglage global ``publish_reference``/``publish_sav_contact``
          ne fait plus autorité pour les produits) ;
        - ``nameplate_allowed`` : liste blanche de ``resolve_sections`` pour la
          plaque publique — champs produit publiés + pseudo-clés référence +
          ``nameplate_specs`` (lignes ``specs``) si la politique les porte.
        """
        keys = [str(key or "").strip() for key in policy_keys]
        keys = [key for key in keys if key]
        key_set = set(keys)
        fields = cls.clean_public_fields(keys)
        custom_ids: list[int] = []
        for key in keys:
            if not key.startswith("custom:"):
                continue
            try:
                field_id = int(key.split(":", 1)[1])
            except (TypeError, ValueError):
                field_id = 0
            if field_id > 0 and field_id not in custom_ids:
                custom_ids.append(field_id)
        return {
            "fields": fields,
            "custom_ids": custom_ids,
            "publish_reference_code": "reference_code" in key_set,
            "publish_reference_designation": "reference_designation" in key_set,
            "publish_sav_contact": "sav_contact" in key_set,
            "nameplate_allowed": set(fields)
            | (
                {"reference_code", "reference_designation", NAMEPLATE_SPECS_FIELD_KEY}
                & key_set
            ),
        }

    @classmethod
    def _sheet_visible_descriptors(
        cls, plan: dict[str, Any], custom_descriptors: dict[int, dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Descripteurs de colonnes (``visible_fields_json``) pour UN plan.

        Depuis le lot P2 ils sont PAR PRODUIT (politique de sa référence), plus
        par run. ``custom_descriptors`` est le catalogue groupé chargé une fois
        (``_custom_field_descriptors``) — ordre global (sort_order, id) conservé
        pour les champs personnalisés, comme avant le lot.
        """
        descriptors = [
            {
                "key": field,
                "label": cls.PUBLIC_FIELDS[field]["label"],
                "source": cls.PUBLIC_FIELDS[field]["source"],
                "sensitive": bool(cls.PUBLIC_FIELDS[field].get("sensitive")),
            }
            for field in plan["fields"]
        ]
        wanted = set(plan["custom_ids"])
        descriptors.extend(
            descriptor
            for field_id, descriptor in custom_descriptors.items()
            if field_id in wanted
        )
        return descriptors

    def _custom_field_descriptors(
        self, custom_field_ids: Sequence[int]
    ) -> dict[int, dict[str, Any]]:
        """Descripteurs des champs personnalisés ACTIFS demandés, en UNE requête.

        Dict ordonné par (sort_order, id) — l'ordre d'insertion sert d'ordre
        d'affichage stable pour ``_sheet_visible_descriptors``. Un id inactif ou
        inexistant est simplement absent (jamais publié).
        """
        wanted = {int(value) for value in custom_field_ids if value}
        if not wanted:
            return {}
        descriptors: dict[int, dict[str, Any]] = {}
        for row in self._rows(
            """
            SELECT id, field_key, label
            FROM product_custom_fields
            WHERE is_active = 1
            ORDER BY sort_order, id
            """
        ):
            field_id = int(row["id"])
            if field_id in wanted:
                descriptors[field_id] = {
                    "key": f"custom_{field_id}",
                    "label": row["label"],
                    "source": f"product_custom_field_values.field_id={field_id}",
                    "sensitive": False,
                }
        return descriptors

    @staticmethod
    def _custom_entry_field_id(entry: dict[str, Any]) -> int:
        """Id porté par une entrée de payload ``custom_<id>`` — 0 si malformée."""
        key = str(entry.get("key") or "")
        try:
            return int(key.rsplit("_", 1)[1])
        except (IndexError, TypeError, ValueError):
            return 0

    def _sync_public_product_sheets(self, target) -> int:
        # Schéma miroir créé par 'mirror-migrate upgrade' (alembic/mirror) :
        # plus aucun DDL ici (mission prod — pas de DDL au runtime).
        app_settings = AppSettingRepository(self.source_db)
        # Gouvernance PAR RÉFÉRENCE (lot P2) : la config globale
        # ``public_product_sheet_settings`` (fields, custom_field_ids,
        # publish_reference, publish_sav_contact) ne fait PLUS autorité pour les
        # produits — chaque produit publie selon la politique ``product_sheet``
        # de SA référence (``reference_publication_fields``, lot P1), résolue en
        # plan par ``sheet_publication_plan``. Les clés globales et leur écran
        # restent en place (retrait au lot P5).
        qr_template = app_settings.qr_url_template()
        # Filtre d'éligibilité statut (v1.32.0) : seuls les produits « Expédié et
        # aval » (PUBLIC_MIRROR_STATUSES) sont copiés au miroir — décision PO
        # 2026-07-24. Les séries en amont d'« Expédié » ne partent JAMAIS au
        # miroir, donc ne sont résolubles par AUCUN canal public (recherche série,
        # /p/{token}, ?sn=…). Placeholders liés (:mstatut_N), zéro interpolation.
        status_params = {
            f"mstatut_{index}": statut for index, statut in enumerate(PUBLIC_MIRROR_STATUSES)
        }
        status_placeholders = ", ".join(f":{name}" for name in status_params)
        # v1.2.0 : ``reference_code``/``reference_designation`` = identité de la
        # référence COMMERCIALE (produit → article → commerciale) — les surfaces
        # publiques n'affichent plus l'identité article.
        rows = self._rows(
            f"""
            SELECT
              p.id,
              p.serial,
              p.public_token,
              p.product_family_id,
              p.reference_id,
              r.commercial_reference_id,
              f.name AS product_family,
              COALESCE(c.nom, p.produit) AS sous_ensemble,
              cr.code AS reference_code,
              cr.designation AS reference_designation,
              r.sous_ensemble_id AS reference_sous_ensemble_id,
              p.statut,
              p.client,
              p.date_fab,
              p.commentaire,
              p.created_at,
              p.updated_at,
              q.resultat AS quality_resultat,
              q.completed_steps,
              q.total_steps,
              q.updated_at AS quality_updated_at
            FROM Serial_Number p
            LEFT JOIN product_families f ON f.id = p.product_family_id
            LEFT JOIN sous_ensemble_produit c ON c.id = p.sous_ensemble_id
            LEFT JOIN product_references r ON r.id = p.reference_id
            LEFT JOIN commercial_references cr ON cr.id = r.commercial_reference_id
            LEFT JOIN controles_qualite q ON q.serial = p.serial
            WHERE p.deleted_at IS NULL
              AND p.statut IN ({status_placeholders})
            ORDER BY p.id
            """,  # nosec B608 — placeholders = ":mstatut_N" (SQLAlchemy bound), valeurs = PUBLIC_MIRROR_STATUSES (constante interne)
            status_params,
        )
        # Point d'accroche post-succès (auto-grant portail) : série + client
        # RÉELS de chaque produit publié, indépendamment des champs choisis pour
        # l'affichage public. Capturé ici, exposé par ``run`` en cas de succès.
        self._published_products = [
            {"serial": str(row.get("serial") or ""), "client": str(row.get("client") or "")}
            for row in rows
        ]
        # ── Politiques de publication PAR RÉFÉRENCE COMMERCIALE (v1.2.0) ────
        # Chargement groupé (patron ``specs_by_reference_ids``) : les politiques
        # ``product_sheet`` de TOUTES les commerciales du lot en UNE requête,
        # résolues en un plan PAR ARTICLE (les plans restent indexés par
        # référence article : la revalidation des ``custom:<id>`` et les specs
        # dépendent du produit, donc de son article) — jamais de requête dans
        # la boucle produits. Commerciale sans ligne = tout interne (seul
        # ``serial`` reste, structurel) : la confidentialité gagne.
        publication_repo = CommercialReferencePublicationRepository(self.source_db)
        reference_rows: dict[int, dict[str, Any]] = {}
        for row in rows:
            reference_id = int(row.get("reference_id") or 0)
            if reference_id and reference_id not in reference_rows:
                reference_rows[reference_id] = row
        commercial_by_article: dict[int, int] = {
            reference_id: int(row.get("commercial_reference_id") or 0)
            for reference_id, row in reference_rows.items()
        }
        policies = publication_repo.policies_by_reference_ids(
            sorted({cid for cid in commercial_by_article.values() if cid}),
            SURFACE_PRODUCT_SHEET,
        )
        plans: dict[int, dict[str, Any]] = {
            reference_id: self.sheet_publication_plan(
                policies.get(commercial_by_article[reference_id], [])
            )
            for reference_id in reference_rows
        }
        # Mode sûr §18 : produit sans référence valide → jeu MINIMAL SÛR du
        # repository P1 (jamais de repli sur la config globale) + UN événement
        # système journalisé (``allowed_fields(None)`` porte l'événement, la
        # constante porte l'ordre d'affichage).
        safe_plan: dict[str, Any] | None = None
        if any(not row.get("reference_id") for row in rows):
            safe_allowed = publication_repo.allowed_fields(None, SURFACE_PRODUCT_SHEET)
            safe_plan = self.sheet_publication_plan(
                [
                    key
                    for key in DEFAULT_REFERENCE_PUBLICATION[SURFACE_PRODUCT_SHEET]
                    if key in safe_allowed
                ]
            )
        # Champs personnalisés ``custom:<id>`` : applicabilité REVALIDÉE à la
        # référence au moment de la synchro (même résolution que la validation
        # d'écriture du lot P1 — ``ProductFieldRepository.active_fields`` :
        # global / sous-ensemble parent / référence). Une requête par référence
        # DISTINCTE publiant des customs, hors boucle produits.
        field_repo = ProductFieldRepository(self.source_db)
        for reference_id, plan in plans.items():
            if not plan["custom_ids"]:
                continue
            reference_row = reference_rows[reference_id]
            applicable_ids = {
                int(field["id"])
                for field in field_repo.active_fields(
                    category_id=reference_row.get("reference_sous_ensemble_id"),
                    reference_id=reference_id,
                )
            }
            plan["custom_ids"] = [
                field_id for field_id in plan["custom_ids"] if field_id in applicable_ids
            ]
        # Valeurs et descripteurs chargés UNE fois pour l'union des customs
        # publiés, puis filtrés PAR produit selon le plan de sa référence.
        union_custom_ids: list[int] = []
        for plan in plans.values():
            for field_id in plan["custom_ids"]:
                if field_id not in union_custom_ids:
                    union_custom_ids.append(field_id)
        custom_values = self._custom_values_for_public_sheet(union_custom_ids)
        custom_descriptors = self._custom_field_descriptors(union_custom_ids)
        all_plans = list(plans.values())
        if safe_plan is not None:
            all_plans.append(safe_plan)
        for plan in all_plans:
            plan["visible_fields_json"] = json.dumps(
                self._sheet_visible_descriptors(plan, custom_descriptors),
                ensure_ascii=False,
            )
            plan["custom_id_set"] = set(plan["custom_ids"])
        # Distributeur SAV du client (v2.60.0) : index chargé une fois. Résolu par
        # produit pour router le bouton SAV public sans jamais exposer le client.
        client_repo = ClientRepository(self.source_db)
        sav_index = client_repo.sav_index()
        # #6 plaque signalétique : identité fabricant GLOBALE + specs « Conformité »
        # PAR RÉFÉRENCE, chargées une fois. Publiées comme donnée méta (_nameplate)
        # uniquement si la plaque est activée. Données publiques par nature (plaque
        # CE légalement visible) : aucune donnée interne/client exposée ici.
        nameplate_repo = NameplateRepository(self.source_db)
        nameplate_template = nameplate_repo.template()
        nameplate_specs_by_ref: dict[int, list[dict[str, Any]]] = {}
        if nameplate_template["enabled"]:
            # v1.2.0 : les specs « Conformité » vivent sur la COMMERCIALE —
            # chargées par commerciale puis projetées par ARTICLE (clé de la
            # boucle produits, inchangée).
            specs_by_commercial = nameplate_repo.specs_by_commercial_reference_ids(
                sorted({cid for cid in commercial_by_article.values() if cid})
            )
            nameplate_specs_by_ref = {
                reference_id: specs_by_commercial.get(commercial_id, [])
                for reference_id, commercial_id in commercial_by_article.items()
            }
            # §9 (lot P2) : l'alerte D4 devient PAR RÉFÉRENCE — une ligne
            # ``field`` marquée « obligatoire » mais interdite par la politique
            # d'une référence ne s'affichera JAMAIS pour ses produits (la
            # confidentialité gagne, invariant inviolable) : on ne force pas
            # l'affichage, on prévient l'admin en nommant référence et champ.
            # UNE passe par référence distincte du lot (jamais par produit),
            # plus une pour le groupe « sans référence » (mode sûr §18). Appel
            # côté intranet (isolation F3 — jamais depuis ``public_main``).
            for reference_id, plan in plans.items():
                self._alert_unsynced_mandatory_fields(
                    nameplate_template["sections"],
                    plan["nameplate_allowed"],
                    reference_code=str(
                        reference_rows[reference_id].get("reference_code") or ""
                    ),
                )
            if safe_plan is not None:
                self._alert_unsynced_mandatory_fields(
                    nameplate_template["sections"], safe_plan["nameplate_allowed"]
                )
        mirror_rows: list[dict[str, Any]] = []
        for row in rows:
            # Plan de SA référence ; sans référence → plan minimal sûr (§18),
            # calculé plus haut (jamais None quand on arrive ici).
            reference_id = int(row.get("reference_id") or 0)
            plan = plans[reference_id] if reference_id else safe_plan
            quality_progress = ""
            if row.get("total_steps"):
                quality_progress = f"{int(row.get('completed_steps') or 0)} / {int(row.get('total_steps') or 0)} etapes"
            payload: list[dict[str, Any]] = []
            clean_row: dict[str, Any] = {
                "id": row["id"],
                "serial": row["serial"],
                # LOT 4 : jeton opaque publié dans le miroir (clé de résolution
                # publique). Le lien QR encode ce jeton, jamais le numéro de série.
                "public_token": row.get("public_token"),
                "product_family_id": row.get("product_family_id"),
                "qr_url": build_public_token_url(
                    str(row.get("public_token") or ""),
                    self.settings.base_url,
                    qr_template,
                    mirror_base_url=app_settings.public_base_url(self.settings.mirror_base_url),
                ),
                "product_family": None,
                "sous_ensemble": None,
                "statut": None,
                "client": None,
                "date_fab": None,
                "commentaire": None,
                "created_at": None,
                "updated_at": None,
                "quality_resultat": None,
                "quality_progress": None,
                "quality_updated_at": None,
            }
            value_by_field = {
                "serial": row.get("serial"),
                "product_family": row.get("product_family"),
                "sous_ensemble": row.get("sous_ensemble"),
                "statut": row.get("statut"),
                "client": row.get("client"),
                "date_fab": row.get("date_fab"),
                "commentaire": row.get("commentaire"),
                "created_at": row.get("created_at"),
                "updated_at": row.get("updated_at"),
                "quality_resultat": row.get("quality_resultat"),
                "quality_progress": quality_progress,
                "quality_updated_at": row.get("quality_updated_at"),
            }
            for field in plan["fields"]:
                if field in clean_row:
                    clean_row[field] = value_by_field.get(field)
                payload.append(
                    {
                        "key": field,
                        "label": self.PUBLIC_FIELDS[field]["label"],
                        "value": self._public_value(value_by_field.get(field)),
                        "source": self.PUBLIC_FIELDS[field]["source"],
                    }
                )
            # Référence + désignation : identité de la COMMERCIALE (v1.2.0),
            # gouvernée par LEURS clés dans la politique de la commerciale
            # (``reference_code`` / ``reference_designation`` — lot P2 ;
            # l'ex-réglage global ``publish_reference`` ne fait plus autorité).
            # Affichées seulement si le produit porte une référence.
            ref_code = str(row.get("reference_code") or "").strip()
            ref_designation = str(row.get("reference_designation") or "").strip()
            if plan["publish_reference_code"] and ref_code:
                payload.append(
                    {
                        "key": "reference_code",
                        "label": "Référence",
                        "value": ref_code,
                        "source": "commercial_references.code",
                    }
                )
            if plan["publish_reference_designation"] and ref_designation:
                payload.append(
                    {
                        "key": "reference_designation",
                        "label": "Désignation",
                        "value": ref_designation,
                        "source": "commercial_references.designation",
                    }
                )
            # Champs personnalisés : valeurs chargées pour l'UNION des customs
            # publiés, filtrées ici sur la politique de LA référence du produit
            # (``custom:<id>``) — aucune fuite croisée entre références.
            custom_payload = [
                entry
                for entry in custom_values.get(int(row["id"]), [])
                if self._custom_entry_field_id(entry) in plan["custom_id_set"]
            ]
            payload.extend(custom_payload)
            # Entrées « méta » (clé préfixée « _ ») : jamais affichées comme champ,
            # extraites côté lecture pour router le bouton SAV vers le client.
            # ``sav_contact`` absent de la politique de la référence (lot P2 —
            # remplace l'ex-réglage global ``publish_sav_contact``) → RIEN n'est
            # ajouté au payload (R4 — retrait réel, pas un masquage à l'affichage).
            client_sav = (
                sav_index.get(ClientRepository.normalize(row.get("client") or ""))
                if plan["publish_sav_contact"]
                else None
            )
            if client_sav is not None:
                payload.append({"key": "_sav_email", "label": "", "value": client_sav.email_sav, "source": ""})
                payload.append({"key": "_sav_title", "label": "", "value": client_sav.nom, "source": ""})
            # #6 plaque signalétique : gabarit global RÉSOLU pour ce produit
            # (text / field / specs-par-référence), publié si la plaque est
            # activée. La liste blanche est celle du plan de SA référence (lot
            # P2) : lignes ``field`` filtrées par les champs publiés, lignes
            # ``specs`` par le pseudo-champ ``nameplate_specs`` de la politique.
            if nameplate_template["enabled"]:
                product_values = {
                    "serial": row.get("serial"),
                    "product_family": row.get("product_family"),
                    "sous_ensemble": row.get("sous_ensemble"),
                    "reference_code": row.get("reference_code"),
                    "reference_designation": row.get("reference_designation"),
                    "statut": row.get("statut"),
                    "date_fab": row.get("date_fab"),
                    "client": row.get("client"),
                }
                resolved_sections = NameplateRepository.resolve_sections(
                    nameplate_template["sections"],
                    product_values,
                    nameplate_specs_by_ref.get(reference_id, []),
                    allowed_fields=plan["nameplate_allowed"],
                )
                nameplate_block = {
                    "sections": resolved_sections,
                    "made_in_france": nameplate_template["made_in_france"],
                }
                payload.append({
                    "key": "_nameplate",
                    "label": "",
                    "value": json.dumps(nameplate_block, ensure_ascii=False),
                    "source": "",
                })
            clean_row["custom_values_json"] = json.dumps(custom_payload, ensure_ascii=False)
            clean_row["payload_json"] = json.dumps(payload, ensure_ascii=False)
            # Descripteurs PAR PRODUIT depuis le lot P2 (politique de sa
            # référence) — sérialisés une fois par plan, plus par run.
            clean_row["visible_fields_json"] = plan["visible_fields_json"]
            mirror_rows.append(clean_row)

        return self._replace_rows(
            target,
            "mirror_public_product_sheets",
            [
                "id",
                "serial",
                "public_token",
                "product_family_id",
                "qr_url",
                "product_family",
                "sous_ensemble",
                "statut",
                "client",
                "date_fab",
                "commentaire",
                "created_at",
                "updated_at",
                "quality_resultat",
                "quality_progress",
                "quality_updated_at",
                "custom_values_json",
                "payload_json",
                "visible_fields_json",
            ],
            mirror_rows,
        )

    def _custom_values_for_public_sheet(self, custom_field_ids: list[int]) -> dict[int, list[dict[str, Any]]]:
        if not custom_field_ids:
            return {}
        ids = ", ".join(str(int(value)) for value in custom_field_ids)
        rows = self._rows(
            f"""
            SELECT
              v.product_id,
              v.field_id,
              f.label AS field_label,
              v.value
            FROM product_custom_field_values v
            JOIN product_custom_fields f ON f.id = v.field_id
            JOIN Serial_Number p ON p.id = v.product_id
            WHERE v.field_id IN ({ids})
              AND f.is_active = 1
              AND p.deleted_at IS NULL
            ORDER BY p.id, f.sort_order, f.id
            """  # nosec B608 — ids = str(int(v)) pour chaque valeur : seules des entiers peuvent apparaître
        )
        values: dict[int, list[dict[str, Any]]] = {}
        for row in rows:
            values.setdefault(int(row["product_id"]), []).append(
                {
                    "key": f"custom_{row['field_id']}",
                    "label": row["field_label"],
                    "value": self._public_value(row.get("value")),
                    "source": f"product_custom_field_values.field_id={row['field_id']}",
                }
            )
        return values

    @staticmethod
    def _public_value(value: Any) -> str:
        if value is None:
            return ""
        return str(value)
