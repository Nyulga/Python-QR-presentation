"""Repository des références COMMERCIALES (catalogue plat, mission v1.2.0).

Rôle du fichier :
    Encapsule les requêtes de la table ``commercial_references`` : le catalogue
    PLAT des identités publiques (code + désignation). Chaque référence ARTICLE
    (``product_references``) pointe obligatoirement vers sa commerciale ;
    plusieurs articles peuvent partager la même. Consommé par la fenêtre
    « Références commerciales », la carte article (lien), l'import catalogue et
    les résolveurs des surfaces publiques (documents logistique, aperçu fiche).

Couche : infrastructure (accès données). Ne décide PAS de la transaction : le
    ``commit`` est porté par les cas d'usage (``app/application/``). CRUD en SQL
    portable (testable sur SQLite), mêmes garde-fous que le catalogue article :
    code unique, suppression bloquée si des articles portent la commerciale.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.models import CommercialReference, Reference, utc_now


class CommercialReferenceRepository:
    """Références commerciales : liste, recherche, création, édition, archivage."""

    def __init__(self, db: Session) -> None:
        self.db = db

    @staticmethod
    def _to_dict(ref: CommercialReference) -> dict[str, Any]:
        return {
            "id": ref.id,
            "code": ref.code,
            "designation": ref.designation or "",
            "is_active": bool(ref.is_active),
            "sort_order": ref.sort_order,
        }

    def by_id(self, commercial_reference_id: int | None) -> dict[str, Any] | None:
        ref = (
            self.db.get(CommercialReference, int(commercial_reference_id or 0))
            if commercial_reference_id
            else None
        )
        return self._to_dict(ref) if ref else None

    def by_code(self, code: str) -> dict[str, Any] | None:
        clean = str(code or "").strip()
        if not clean:
            return None
        ref = self.db.scalar(
            select(CommercialReference).where(CommercialReference.code == clean).limit(1)
        )
        return self._to_dict(ref) if ref else None

    def list_all(self, include_inactive: bool = True) -> list[dict[str, Any]]:
        """Catalogue commercial trié (ordre d'affichage puis code).

        ``include_inactive`` par défaut True : la fenêtre d'administration montre
        aussi les archivées ; les menus de saisie passent ``False``.
        """
        stmt = select(CommercialReference)
        if not include_inactive:
            stmt = stmt.where(CommercialReference.is_active.is_(True))
        stmt = stmt.order_by(
            CommercialReference.sort_order.asc(), CommercialReference.code.asc()
        )
        return [self._to_dict(ref) for ref in self.db.scalars(stmt).all()]

    def by_article_reference_id(self, reference_id: int | None) -> dict[str, Any] | None:
        """Commerciale liée à UNE référence article (résolution produit → public)."""
        clean = int(reference_id or 0)
        if not clean:
            return None
        article = self.db.get(Reference, clean)
        if article is None:
            return None
        return self.by_id(article.commercial_reference_id)

    def codes_by_article_reference_ids(
        self, reference_ids: list[int | None]
    ) -> dict[int, dict[str, Any]]:
        """Identité COMMERCIALE par id de référence ARTICLE, en UNE requête.

        Sert aux documents logistique (packing list / bon de livraison) : les
        lignes produit portent ``reference_id`` (article) ; les colonnes
        publiques affichent le code/la désignation de la commerciale liée.
        Résultat : ``{article_id: {"id", "code", "designation"}}`` — les ids
        nuls ou sans commerciale résolue sont absents.
        """
        ids = {int(r) for r in reference_ids if r}
        if not ids:
            return {}
        rows = self.db.execute(
            select(Reference.id, CommercialReference)
            .join(
                CommercialReference,
                CommercialReference.id == Reference.commercial_reference_id,
            )
            .where(Reference.id.in_(ids))
        ).all()
        return {
            int(article_id): {
                "id": int(ref.id),
                "code": ref.code,
                "designation": ref.designation or "",
            }
            for article_id, ref in rows
        }

    def add(self, code: str, designation: str = "") -> dict[str, Any] | None:
        """Crée une référence commerciale (code unique au catalogue commercial).

        Un doublon renvoie ``None`` (création refusée, pas d'écrasement). La
        politique de publication PAR DÉFAUT naît avec la commerciale (§17 —
        déplacé du catalogue article : les surfaces publiques suivent la
        commerciale depuis v1.2.0).
        """
        clean_code = str(code or "").strip()[:80]
        if not clean_code:
            return None
        if self.db.scalar(
            select(CommercialReference.id)
            .where(CommercialReference.code == clean_code)
            .limit(1)
        ):
            return None
        ref = CommercialReference(
            code=clean_code,
            designation=str(designation or "").strip()[:255],
        )
        self.db.add(ref)
        self.db.flush()
        # Import différé : même raison d'ordre d'initialisation du package que
        # dans ``ReferenceRepository.add`` (historique).
        from app.domain.repositories.commercial_reference_publication import (
            CommercialReferencePublicationRepository,
        )

        CommercialReferencePublicationRepository(self.db).create_default_policy(ref.id)
        return self._to_dict(ref)

    def get_or_create(self, code: str, designation: str = "") -> dict[str, Any] | None:
        """Retrouve la commerciale au ``code`` donné, sinon la crée.

        Comportement « migration » réutilisé par la création d'article sans lien
        explicite et par l'import catalogue : une commerciale existante n'est
        JAMAIS modifiée (sa désignation est conservée). ``None`` si code vide.
        """
        existing = self.by_code(code)
        if existing is not None:
            return existing
        return self.add(code, designation)

    def update(self, commercial_reference_id: int, code: str, designation: str) -> bool:
        """Renomme/édite une commerciale (code + désignation), unicité préservée."""
        ref = self.db.get(CommercialReference, int(commercial_reference_id or 0))
        if ref is None:
            return False
        clean_code = str(code or "").strip()[:80]
        if not clean_code:
            return False
        duplicate = self.db.scalar(
            select(CommercialReference.id)
            .where(CommercialReference.code == clean_code, CommercialReference.id != ref.id)
            .limit(1)
        )
        if duplicate:
            return False
        ref.code = clean_code
        ref.designation = str(designation or "").strip()[:255]
        ref.updated_at = utc_now()
        self.db.flush()
        return True

    def set_active(self, commercial_reference_id: int, is_active: bool) -> bool:
        """Archive (``is_active=False``) ou réactive une commerciale.

        L'archivage la retire des menus de liaison sans toucher les articles qui
        la portent déjà (même règle métier que le catalogue article).
        """
        ref = self.db.get(CommercialReference, int(commercial_reference_id or 0))
        if ref is None:
            return False
        ref.is_active = bool(is_active)
        ref.updated_at = utc_now()
        self.db.flush()
        return True

    def usage_count(self, commercial_reference_id: int) -> int:
        """Nombre de références ARTICLE liées à cette commerciale."""
        return int(
            self.db.scalar(
                select(func.count())
                .select_from(Reference)
                .where(Reference.commercial_reference_id == int(commercial_reference_id or 0))
            )
            or 0
        )

    def delete_unused(self, commercial_reference_id: int) -> tuple[bool, str, int]:
        """Supprime une commerciale UNIQUEMENT si aucun article ne la porte.

        Renvoie ``(supprimée, code, nombre_de_blocages)``. Le schéma double la
        garde (FK RESTRICT) ; ici le refus est propre (message métier, pas
        d'IntegrityError). Aucune perte de donnée : réaffecter les articles ou
        archiver la commerciale d'abord.
        """
        ref = self.db.get(CommercialReference, int(commercial_reference_id or 0))
        if ref is None:
            return False, "", 0
        blockers = self.usage_count(ref.id)
        if blockers:
            return False, ref.code, blockers
        code = ref.code
        self.db.delete(ref)
        self.db.flush()
        return True, code, 0
