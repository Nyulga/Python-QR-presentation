"""Politique de publication publique par référence (gouvernance, lot P1).

Couche : infrastructure (accès MySQL). Une ligne ``reference_publication_fields``
= « cette référence publie cette clé sur cette surface » (``product_sheet`` =
fiche publique/QR, ``bundle``).

Règles structurelles (à ne jamais contourner) :
- L'ABSENCE de ligne = champ INTERNE. Un champ ajouté dans une version future ne
  devient donc JAMAIS public automatiquement : il faut une ligne explicite par
  référence — il n'existe aucun « publier par défaut » implicite à la lecture.
- La liste blanche est SERVEUR : ``replace_surface`` refuse toute clé inconnue,
  toute clé ``sensitive`` (aujourd'hui ``commentaire`` — deny-list
  infranchissable, même cochée par un superadmin) et tout ``custom:<id>``
  inexistant, inactif ou non applicable à la référence. ``client`` reste une
  clé AUTORISÉE (interne par défaut, cochable — décision PO).
- Référence absente/inconnue → ``allowed_fields`` retourne le JEU MINIMAL SÛR
  (= ``DEFAULT_REFERENCE_PUBLICATION``, une seule constante, pas de deuxième
  liste) et journalise un événement système (§18).

Socle DORMANT dans ce lot : aucun consommateur (sync miroir, plaque, bundles,
écrans) ne lit encore cette table — bascule aux lots P2/P3.
"""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.logging import record_system_event
from app.domain.models import Reference, ReferencePublicationField, User, utc_now
from app.domain.repositories.logger import ProductLogger
from app.domain.repositories.product_field import ProductFieldRepository

SURFACE_PRODUCT_SHEET = "product_sheet"
SURFACE_BUNDLE = "bundle"
SURFACES: tuple[str, ...] = (SURFACE_PRODUCT_SHEET, SURFACE_BUNDLE)

# Pseudo-clés propres à la fiche publique, hors liste blanche produit de la
# sync : identité de la référence (2 clés, ex-réglage ``publish_reference``),
# contact SAV (ex-réglage ``publish_sav_contact``) et lignes « specs » de la
# plaque signalétique (ex-``enabled`` du gabarit). PUBLIQUE depuis le lot P4 :
# la matrice « Publication publique » des cartes référence s'y construit.
SHEET_EXTRA_KEYS: tuple[str, ...] = (
    "reference_code",
    "reference_designation",
    "sav_contact",
    "nameplate_specs",
)
_CUSTOM_PREFIX = "custom:"
_MAX_KEY_LENGTH = 120

# §17 — LA constante unique des défauts d'une nouvelle référence, qui est AUSSI
# le jeu minimal sûr du mode dégradé (§18) : identité produit + identité de la
# référence sur la fiche, identité produit seule côté bundle. Tout le reste est
# interne tant qu'un administrateur ne l'a pas coché explicitement.
# NB : « référence » n'a pas encore de clé côté bundle (``PUBLIC_BUNDLE_FIELDS``
# n'en expose pas) — le trio d'identité bundle s'arrête donc au sous-ensemble.
DEFAULT_REFERENCE_PUBLICATION: dict[str, tuple[str, ...]] = {
    SURFACE_PRODUCT_SHEET: (
        "serial",
        "product_family",
        "sous_ensemble",
        "reference_code",
        "reference_designation",
    ),
    SURFACE_BUNDLE: ("product_serial", "product_family", "sous_ensemble"),
}


class ReferencePublicationRepository:
    """Lecture / remplacement atomique de la politique de publication d'une référence.

    v1.2.0 : la logique (lecture groupée, remplacement atomique, liste blanche
    serveur, défauts §17, mode sûr §18) est PARAMÉTRÉE par les attributs de
    classe ci-dessous pour être partagée avec le catalogue COMMERCIAL
    (``CommercialReferencePublicationRepository`` — même colonne ``reference_id``
    dans les deux tables satellites, seule la table visée change). Les surfaces
    publiques lisent désormais la politique de la COMMERCIALE ; cette classe
    article reste la base commune (et l'accès aux données historiques, conservées).
    """

    # Paramétrage article/commercial (v1.2.0) — surchargé par la déclinaison
    # commerciale : modèle de lignes, modèle de référence, libellé humain des
    # messages et préfixe des événements système (dataset + dedup_key).
    _FIELD_MODEL: type = ReferencePublicationField
    _REF_MODEL: type = Reference
    _REF_LABEL = "référence"
    _EVENT_PREFIX = "reference_publication"
    _LOG_ACTION = "reference_publication_updated"

    def __init__(self, db: Session) -> None:
        self.db = db

    # ── Lecture ─────────────────────────────────────────────────────────────
    def policy(self, reference_id: int) -> dict[str, list[str]]:
        """Politique complète d'une référence : ``{surface: [field_key, ...]}``.

        Ordre STABLE = ordre d'insertion (tri par id — ``replace_surface`` et la
        migration 0025 insèrent dans l'ordre choisi). Les deux surfaces sont
        toujours présentes dans le résultat (liste vide = tout interne).
        """
        result: dict[str, list[str]] = {surface: [] for surface in SURFACES}
        model = self._FIELD_MODEL
        rows = self.db.scalars(
            select(model)
            .where(model.reference_id == int(reference_id or 0))
            .order_by(model.id.asc())
        ).all()
        for row in rows:
            result.setdefault(row.surface, []).append(row.field_key)
        return result

    def allowed_fields(self, reference_id: int | None, surface: str) -> set[str]:
        """Clés publiables de ``reference_id`` sur ``surface`` — API des consommateurs.

        Mode sûr (§18) : référence None/0/inconnue → jeu MINIMAL SÛR
        (``DEFAULT_REFERENCE_PUBLICATION[surface]``) + UN événement système
        journalisé (même canal mini-Sentry que les alertes de la sync miroir).
        Une référence EXISTANTE sans ligne pour la surface renvoie un ensemble
        vide : tout interne — la confidentialité gagne, ce n'est pas le mode sûr.
        """
        self._require_surface(surface)
        clean_id = int(reference_id or 0)
        if not clean_id or self.db.get(self._REF_MODEL, clean_id) is None:
            record_system_event(
                "system",
                (
                    f"Politique de publication demandée pour une {self._REF_LABEL} "
                    f"inconnue (id={reference_id!r}, surface « {surface} ») : "
                    "publication minimale sûre appliquée."
                ),
                severity="warning",
                metadata={
                    "reference_id": reference_id,
                    "surface": surface,
                    "dataset": self._EVENT_PREFIX,
                },
                dedup_key=f"{self._EVENT_PREFIX}_unknown|{surface}",
            )
            return set(DEFAULT_REFERENCE_PUBLICATION[surface])
        model = self._FIELD_MODEL
        rows = self.db.scalars(
            select(model.field_key).where(
                model.reference_id == clean_id,
                model.surface == surface,
            )
        ).all()
        return set(rows)

    def allowed_fields_by_reference(
        self, reference_ids: Iterable[int], surface: str
    ) -> dict[int, set[str]]:
        """Version GROUPÉE de ``allowed_fields`` pour les consommateurs par lot.

        La sync miroir traite des centaines de produits/membres par run : deux
        requêtes quel que soit le nombre de références (existence, puis
        politiques) — jamais de N+1 dans les boucles de synchronisation
        (bundles P3, fiches P2). Sémantique STRICTEMENT alignée sur
        ``allowed_fields`` :

        - id inconnu → jeu MINIMAL SÛR (§18) + UN événement système (même
          ``dedup_key`` que le chemin unitaire, ids fautifs en métadonnées) ;
        - référence existante sans ligne pour la surface → ensemble VIDE (tout
          interne — la confidentialité gagne, ce n'est pas le mode sûr) ;
        - les valeurs None/0 de l'entrée sont ignorées : un consommateur gère
          ses éléments SANS référence via ``allowed_fields(None, surface)``
          (zéro SQL — court-circuit —, même journal).

        Résultat : une entrée par id NON NUL distinct de ``reference_ids``.
        """
        self._require_surface(surface)
        clean_ids = {int(value) for value in reference_ids if value}
        if not clean_ids:
            return {}
        ref_model = self._REF_MODEL
        existing_ids = set(
            self.db.scalars(select(ref_model.id).where(ref_model.id.in_(clean_ids))).all()
        )
        unknown_ids = clean_ids - existing_ids
        if unknown_ids:
            record_system_event(
                "system",
                (
                    f"Politique de publication demandée pour {len(unknown_ids)} "
                    f"{self._REF_LABEL}(s) inconnue(s) (surface « {surface} ») : "
                    "publication minimale sûre appliquée."
                ),
                severity="warning",
                metadata={
                    "reference_ids": sorted(unknown_ids),
                    "surface": surface,
                    "dataset": self._EVENT_PREFIX,
                },
                dedup_key=f"{self._EVENT_PREFIX}_unknown|{surface}",
            )
        result: dict[int, set[str]] = {
            ref_id: set(DEFAULT_REFERENCE_PUBLICATION[surface]) for ref_id in unknown_ids
        }
        result.update({ref_id: set() for ref_id in existing_ids})
        model = self._FIELD_MODEL
        rows = self.db.execute(
            select(
                model.reference_id,
                model.field_key,
            ).where(
                model.reference_id.in_(existing_ids),
                model.surface == surface,
            )
        ).all() if existing_ids else []
        for ref_id, field_key in rows:
            result[int(ref_id)].add(field_key)
        return result

    def policies_by_reference_ids(
        self, reference_ids: list[int], surface: str
    ) -> dict[int, list[str]]:
        """Politiques d'une surface pour un LOT de références, en UNE requête.

        Patron ``specs_by_reference_ids`` (chargement groupé de la sync miroir,
        lot P2 — jamais de N+1 dans la boucle produits). Ordre STABLE par
        référence (id croissant = ordre d'insertion, comme ``policy``). Une
        référence absente du résultat n'a AUCUNE ligne pour la surface : tout
        interne — la confidentialité gagne. Ce n'est PAS le mode sûr §18, qui
        ne concerne que les produits SANS référence valide (``allowed_fields``
        avec id None/inconnu).
        """
        self._require_surface(surface)
        clean = [int(value) for value in reference_ids if value]
        if not clean:
            return {}
        model = self._FIELD_MODEL
        rows = self.db.scalars(
            select(model)
            .where(
                model.reference_id.in_(clean),
                model.surface == surface,
            )
            .order_by(model.id.asc())
        ).all()
        out: dict[int, list[str]] = {}
        for row in rows:
            out.setdefault(int(row.reference_id), []).append(row.field_key)
        return out

    # ── Écriture ────────────────────────────────────────────────────────────
    def replace_surface(
        self,
        reference_id: int,
        surface: str,
        field_keys: list[str],
        user: User | dict | None,
    ) -> list[str]:
        """Remplace ATOMIQUEMENT la politique d'une surface (delete + insert).

        Toute la validation précède la première écriture : une ``ValueError``
        (surface ou référence inconnue, clé hors liste blanche serveur, clé
        ``sensitive``, ``custom:<id>`` inexistant/inactif/inapplicable) laisse
        la politique STRICTEMENT inchangée. Flush sans commit : la transaction
        appartient à l'appelant. Renvoie la liste nettoyée effectivement posée.
        """
        self._require_surface(surface)
        reference = self.db.get(self._REF_MODEL, int(reference_id or 0))
        if reference is None:
            raise ValueError(f"{self._REF_LABEL.capitalize()} inconnue : {reference_id!r}.")

        clean_keys: list[str] = []
        for value in field_keys:
            key = str(value or "").strip()[:_MAX_KEY_LENGTH]
            if key and key not in clean_keys:
                clean_keys.append(key)

        allowed = self._server_whitelist(surface)
        applicable_custom_ids: set[int] | None = None  # calculés au premier custom:
        invalid: list[str] = []
        for key in clean_keys:
            if key.startswith(_CUSTOM_PREFIX):
                if applicable_custom_ids is None:
                    applicable_custom_ids = self._applicable_custom_ids(reference)
                if self._custom_id(key) not in applicable_custom_ids:
                    invalid.append(key)
            elif key not in allowed:
                invalid.append(key)
        if invalid:
            raise ValueError(
                "Clé(s) de publication refusée(s) (hors liste blanche serveur, "
                f"sensible, ou champ personnalisé inapplicable) : {', '.join(invalid)}."
            )

        model = self._FIELD_MODEL
        old_keys = self.policy(reference.id).get(surface, [])
        self.db.execute(
            delete(model).where(
                model.reference_id == reference.id,
                model.surface == surface,
            )
        )
        now = utc_now()
        for key in clean_keys:
            self.db.add(
                model(
                    reference_id=reference.id,
                    surface=surface,
                    field_key=key,
                    created_at=now,
                )
            )
        self.db.flush()
        ProductLogger(self.db).log(
            user,
            "*",
            self._LOG_ACTION,
            {"reference_id": reference.id, "surface": surface, "fields": old_keys},
            {"reference_id": reference.id, "surface": surface, "fields": clean_keys},
        )
        return clean_keys

    def create_default_policy(self, reference_id: int) -> None:
        """Pose EXPLICITEMENT la politique par défaut d'une référence (§17).

        Des lignes en base, pas d'implicite : appelée à la création
        (``ReferenceRepository.add`` — donc aussi par l'import catalogue et le
        service catalogue, qui passent tous par ``add``). Idempotente : les
        clés déjà présentes ne sont pas dupliquées, celles ajoutées à la main
        ne sont pas retirées. Flush sans commit (transaction de l'appelant).
        """
        clean_id = int(reference_id or 0)
        if not clean_id:
            return
        model = self._FIELD_MODEL
        existing = {
            (row.surface, row.field_key)
            for row in self.db.scalars(
                select(model).where(model.reference_id == clean_id)
            ).all()
        }
        now = utc_now()
        for surface, keys in DEFAULT_REFERENCE_PUBLICATION.items():
            for key in keys:
                if (surface, key) in existing:
                    continue
                self.db.add(
                    model(
                        reference_id=clean_id,
                        surface=surface,
                        field_key=key,
                        created_at=now,
                    )
                )
        self.db.flush()

    # ── Exposition UI (lot P4) ──────────────────────────────────────────────
    @classmethod
    def publishable_field_keys(cls, surface: str) -> set[str]:
        """Clés cochables de ``surface`` — exposition PUBLIQUE de la liste blanche.

        Même source que la validation de ``replace_surface`` (lot P4) : la
        matrice « Publication publique » des cartes référence se construit
        dessus, jamais sur une copie — une clé qui n'y est pas est soit
        « Interne uniquement » (``sensitive``), soit inconnue.
        """
        cls._require_surface(surface)
        return cls._server_whitelist(surface)

    # ── Internes ────────────────────────────────────────────────────────────
    @staticmethod
    def _require_surface(surface: str) -> None:
        if surface not in SURFACES:
            raise ValueError(f"Surface de publication inconnue : {surface!r}.")

    @staticmethod
    def _server_whitelist(surface: str) -> set[str]:
        """Clés fixes autorisées pour ``surface`` (hors ``custom:<id>``).

        Dérivée des listes blanches de la sync miroir SANS les clés
        ``sensitive`` (deny-list infranchissable — aujourd'hui ``commentaire``).
        Import DIFFÉRÉ de ``mirror_sync`` : ce module est chargé par le package
        ``app.domain.repositories``, que ``mirror_sync`` importe lui-même — un
        import au niveau module créerait un cycle. Les listes restent définies
        dans ``MirrorSyncService`` (décision du brief : ne pas les déménager,
        les référencer — l'éventuel déménagement se décidera aux lots P2/P3).
        """
        from app.domain.mirror_sync import MirrorSyncService

        if surface == SURFACE_PRODUCT_SHEET:
            base = {
                key
                for key, meta in MirrorSyncService.PUBLIC_FIELDS.items()
                if not meta.get("sensitive")
            }
            return base | set(SHEET_EXTRA_KEYS)
        return {
            key
            for key, meta in MirrorSyncService.PUBLIC_BUNDLE_FIELDS.items()
            if not meta.get("sensitive")
        }

    def _applicable_custom_ids(self, reference: Reference) -> set[int]:
        """Ids des champs personnalisés ACTIFS applicables à ``reference``.

        Portées admises : global, sous-ensemble parent, ou la référence
        elle-même — la résolution est celle de ``ProductFieldRepository``
        (``active_fields``), réutilisée, jamais dupliquée.
        """
        fields = ProductFieldRepository(self.db).active_fields(
            category_id=reference.sous_ensemble_id, reference_id=reference.id
        )
        return {int(field["id"]) for field in fields}

    @staticmethod
    def _custom_id(key: str) -> int:
        """Id porté par une clé ``custom:<id>`` — 0 (jamais applicable) si malformée."""
        raw = key[len(_CUSTOM_PREFIX):]
        try:
            return int(raw)
        except (TypeError, ValueError):
            return 0
