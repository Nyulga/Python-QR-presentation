"""Repository des références (versions) de sous-ensemble.

Rôle du fichier :
    Encapsule les requêtes de la table ``product_references`` (3e niveau du
    catalogue : un sous-ensemble peut avoir plusieurs versions référencées, cf.
    modèle ``Reference``). Utilisé par le référentiel intranet (CRUD admin) et,
    dans les lots suivants, par la sélection de référence à l'affectation d'un
    numéro de série.

Couche : infrastructure (accès données). Ne décide PAS de la transaction : le
    ``commit`` est porté par les cas d'usage de la couche application
    (``app/application/``), jamais par la présentation (SKILL §10/§15). Le CRUD
    utilise du SQL portable (pas d'upsert MySQL), donc testable sur SQLite.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.models import (
    Category,
    Product,
    ProductCustomField,
    QualityControlRule,
    Reference,
    utc_now,
)


class ReferenceRepository:
    """Références de sous-ensemble : liste, recherche, création, édition, archivage."""

    def __init__(self, db: Session) -> None:
        self.db = db

    @staticmethod
    def _to_dict(ref: Reference) -> dict[str, Any]:
        return {
            "id": ref.id,
            "sous_ensemble_id": ref.sous_ensemble_id,
            "family_id": ref.family_id,
            "code": ref.code,
            "designation": ref.designation or "",
            "commercial_reference_id": ref.commercial_reference_id,
            "is_active": bool(ref.is_active),
            "sort_order": ref.sort_order,
        }

    def by_id(self, reference_id: int | None) -> dict[str, Any] | None:
        ref = self.db.get(Reference, int(reference_id or 0)) if reference_id else None
        return self._to_dict(ref) if ref else None

    def codes_by_ids(self, reference_ids: list[int | None]) -> dict[int, dict[str, str]]:
        """Code + désignation par id de référence, en UNE requête (lot d'ids).

        Sert à enrichir des listes produit (tableaux Produits / Contrôle qualité)
        avec « Réf » + « Désignation » sans jointure dans chaque requête de liste.
        Les ids nuls sont ignorés.
        """
        ids = {int(r) for r in reference_ids if r}
        if not ids:
            return {}
        rows = self.db.scalars(select(Reference).where(Reference.id.in_(ids))).all()
        return {
            int(r.id): {"code": r.code, "designation": r.designation or ""} for r in rows
        }

    def by_code(self, code: str) -> dict[str, Any] | None:
        clean = str(code or "").strip()
        if not clean:
            return None
        ref = self.db.scalar(select(Reference).where(Reference.code == clean).limit(1))
        return self._to_dict(ref) if ref else None

    def list_for_sous_ensemble(
        self, sous_ensemble_id: int | None, include_inactive: bool = False
    ) -> list[dict[str, Any]]:
        """Références d'un sous-ensemble, triées (ordre d'affichage puis code).

        Par défaut ne renvoie que les références actives (menus de saisie) ;
        ``include_inactive=True`` inclut les archivées (écran d'administration).
        """
        clean = int(sous_ensemble_id or 0)
        if not clean:
            return []
        stmt = select(Reference).where(Reference.sous_ensemble_id == clean)
        if not include_inactive:
            stmt = stmt.where(Reference.is_active.is_(True))
        stmt = stmt.order_by(Reference.sort_order.asc(), Reference.code.asc())
        return [self._to_dict(ref) for ref in self.db.scalars(stmt).all()]

    def by_category_map(self, include_inactive: bool = True) -> dict[int, list[dict[str, Any]]]:
        """Références groupées par sous-ensemble (une seule requête) pour le référentiel.

        ``include_inactive`` par défaut True : l'écran d'administration montre aussi
        les références archivées. Clé du dict = ``sous_ensemble_id``.
        """
        stmt = select(Reference)
        if not include_inactive:
            stmt = stmt.where(Reference.is_active.is_(True))
        stmt = stmt.order_by(
            Reference.sous_ensemble_id.asc(),
            Reference.sort_order.asc(),
            Reference.code.asc(),
        )
        grouped: dict[int, list[dict[str, Any]]] = {}
        for ref in self.db.scalars(stmt).all():
            grouped.setdefault(int(ref.sous_ensemble_id), []).append(self._to_dict(ref))
        return grouped

    def add(
        self,
        sous_ensemble_id: int,
        code: str,
        designation: str = "",
        family_id: int | None = None,
        commercial_reference_id: int | None = None,
        commercial_code: str = "",
        commercial_designation: str = "",
    ) -> dict[str, Any] | None:
        """Crée une référence ARTICLE sous un sous-ensemble.

        Le ``code`` est unique dans tout le catalogue : un doublon renvoie
        ``None`` (création refusée, pas d'écrasement silencieux). ``family_id``
        est déduit du sous-ensemble s'il n'est pas fourni (lien explicite vers le
        produit/famille demandé au niveau catalogue).

        v1.2.0 : tout article pointe OBLIGATOIREMENT vers une référence
        COMMERCIALE. La politique de publication par défaut (§17) naît avec la
        COMMERCIALE (``CommercialReferenceRepository.add``), plus avec l'article
        — les surfaces publiques suivent la commerciale. Résolution du lien :

        - ``commercial_reference_id`` connu → lien direct (import, re-liaison) ;
        - sinon ``commercial_code`` saisi (correctif UI v1.2.1, formulaire
          4 champs) → ``get_or_create`` par code : une commerciale existante est
          RE-LIÉE (partage voulu), et une ``commercial_designation`` saisie met
          à jour la désignation de la commerciale liée (identité publique
          commune) ;
        - sinon → auto-création (ou réutilisation) au MÊME code que l'article,
          désignation commerciale saisie ou, à défaut, celle de l'article
          (comportement du seed de la migration 0026).

        Renvoie la référence créée (dict), ou ``None`` si entrée vide/doublon.
        """
        clean_code = str(code or "").strip()[:80]
        clean_sous = int(sous_ensemble_id or 0)
        if not clean_code or not clean_sous:
            return None
        if self.db.scalar(select(Reference.id).where(Reference.code == clean_code).limit(1)):
            return None
        resolved_family = (
            int(family_id)
            if family_id
            else self.db.scalar(select(Category.family_id).where(Category.id == clean_sous))
        )
        clean_designation = str(designation or "").strip()[:255]
        # Import différé : le package ``repositories`` importe ce module avant
        # les modules commerciaux (ordre d'initialisation).
        from app.domain.repositories.commercial_reference import (
            CommercialReferenceRepository,
        )

        commercials = CommercialReferenceRepository(self.db)
        clean_com_code = str(commercial_code or "").strip()[:80]
        clean_com_designation = str(commercial_designation or "").strip()[:255]
        commercial = commercials.by_id(commercial_reference_id)
        if commercial is None:
            commercial = commercials.get_or_create(
                clean_com_code or clean_code,
                clean_com_designation or clean_designation,
            )
            if (
                commercial is not None
                and clean_com_designation
                and commercial["designation"] != clean_com_designation
            ):
                # Commerciale EXISTANTE re-liée + désignation saisie : l'identité
                # publique commune est mise à jour (règle du correctif UI).
                commercials.update(
                    int(commercial["id"]), commercial["code"], clean_com_designation
                )
                commercial = commercials.by_id(int(commercial["id"]))
        if commercial is None:
            return None
        ref = Reference(
            sous_ensemble_id=clean_sous,
            family_id=resolved_family,
            code=clean_code,
            designation=clean_designation,
            commercial_reference_id=int(commercial["id"]),
        )
        self.db.add(ref)
        self.db.flush()
        return self._to_dict(ref)

    def set_commercial_identity(
        self, reference_id: int, commercial_code: str, commercial_designation: str
    ) -> bool:
        """Applique l'identité commerciale SAISIE sur la carte article (v1.2.1).

        Règles arbitrées (correctif UI — formulaire 4 champs) :
        - ``commercial_code`` saisi et différent du code de la commerciale liée
          → ``get_or_create`` par code + RE-LIAISON (jamais un renommage de la
          commerciale précédente ; devenue orpheline, elle RESTE en base) ;
        - ``commercial_designation`` saisie → met à jour la désignation de la
          commerciale LIÉE après résolution (identité publique commune : vaut
          pour tous les articles qui la partagent) ;
        - champ vide = inchangé (le lien obligatoire n'est jamais vidé).

        Renvoie ``True`` si quelque chose a changé (lien ou désignation).
        """
        ref = self.db.get(Reference, int(reference_id or 0))
        if ref is None:
            return False
        from app.domain.repositories.commercial_reference import (
            CommercialReferenceRepository,
        )

        commercials = CommercialReferenceRepository(self.db)
        linked = commercials.by_id(ref.commercial_reference_id)
        if linked is None:  # lien cassé : impossible via le schéma (FK RESTRICT)
            return False
        changed = False
        clean_com_code = str(commercial_code or "").strip()[:80]
        clean_com_designation = str(commercial_designation or "").strip()[:255]
        if clean_com_code and clean_com_code != linked["code"]:
            target = commercials.get_or_create(clean_com_code, clean_com_designation)
            if target is None:
                return False
            ref.commercial_reference_id = int(target["id"])
            ref.updated_at = utc_now()
            self.db.flush()
            linked = target
            changed = True
        if clean_com_designation and linked["designation"] != clean_com_designation:
            if commercials.update(int(linked["id"]), linked["code"], clean_com_designation):
                changed = True
        return changed

    def update(
        self,
        reference_id: int,
        code: str,
        designation: str,
        commercial_reference_id: int | None = None,
    ) -> bool:
        """Renomme/édite une référence (code + désignation [+ lien commercial]).

        Un ``code`` déjà porté par une AUTRE référence fait échouer (``False``)
        pour préserver l'unicité globale. La propagation de la désignation sur les
        produits rattachés est câblée dans un lot ultérieur (affectation).

        v1.2.0 : ``commercial_reference_id`` (optionnel) re-lie l'article à une
        AUTRE commerciale EXISTANTE ; ``None``/0 = lien inchangé (le lien est
        obligatoire, il ne peut jamais être vidé). Un id inconnu fait échouer.
        """
        ref = self.db.get(Reference, int(reference_id or 0))
        if ref is None:
            return False
        clean_code = str(code or "").strip()[:80]
        if not clean_code:
            return False
        duplicate = self.db.scalar(
            select(Reference.id)
            .where(Reference.code == clean_code, Reference.id != ref.id)
            .limit(1)
        )
        if duplicate:
            return False
        if commercial_reference_id:
            from app.domain.repositories.commercial_reference import (
                CommercialReferenceRepository,
            )

            commercial = CommercialReferenceRepository(self.db).by_id(
                int(commercial_reference_id)
            )
            if commercial is None:
                return False
            ref.commercial_reference_id = int(commercial["id"])
        ref.code = clean_code
        ref.designation = str(designation or "").strip()[:255]
        ref.updated_at = utc_now()
        self.db.flush()
        return True

    def set_active(self, reference_id: int, is_active: bool) -> bool:
        """Archive (``is_active=False``) ou réactive une référence.

        L'archivage la retire des menus de saisie sans détruire l'historique des
        produits qui la portent déjà (règle métier de « suppression »).
        """
        ref = self.db.get(Reference, int(reference_id or 0))
        if ref is None:
            return False
        ref.is_active = bool(is_active)
        ref.updated_at = utc_now()
        self.db.flush()
        return True

    def usage_count(self, reference_id: int) -> int:
        """Nombre de produits (n° de série) rattachés à cette référence."""
        return int(
            self.db.scalar(
                select(func.count())
                .select_from(Product)
                .where(Product.reference_id == int(reference_id or 0))
            )
            or 0
        )

    def config_count(self, reference_id: int) -> int:
        """Nombre d'éléments de configuration scopés à cette référence.

        v2.31.0 : champs personnalisés + règles qualité spécifiques à la référence.
        Sert à bloquer la suppression d'une référence qui porte de la configuration,
        sans perte silencieuse.
        """
        rid = int(reference_id or 0)
        fields = (
            self.db.scalar(
                select(func.count())
                .select_from(ProductCustomField)
                .where(ProductCustomField.reference_id == rid)
            )
            or 0
        )
        rules = (
            self.db.scalar(
                select(func.count())
                .select_from(QualityControlRule)
                .where(QualityControlRule.reference_id == rid)
            )
            or 0
        )
        return int(fields) + int(rules)

    def delete_unused(self, reference_id: int) -> tuple[bool, str, int]:
        """Supprime une référence UNIQUEMENT si rien ne la porte.

        Renvoie ``(supprimée, code, nombre_de_blocages)``. Bloquée si des produits
        la portent OU si de la configuration (champs perso) lui est rattachée : il
        faut d'abord réaffecter/supprimer, ou archiver la référence
        (``set_active(False)``). Aucune perte de donnée.
        """
        ref = self.db.get(Reference, int(reference_id or 0))
        if ref is None:
            return False, "", 0
        blockers = self.usage_count(ref.id) + self.config_count(ref.id)
        if blockers:
            return False, ref.code, blockers
        code = ref.code
        self.db.delete(ref)
        self.db.flush()
        return True, code, 0
