"""Politique de publication publique par référence COMMERCIALE (mission v1.2.0).

Couche : infrastructure (accès MySQL). Déclinaison COMMERCIALE de
``ReferencePublicationRepository`` : même logique (lecture groupée,
remplacement atomique, liste blanche serveur, défauts §17, mode sûr §18),
paramétrée sur la table ``commercial_reference_publication_fields`` et le
catalogue ``commercial_references``. Depuis v1.2.0, les surfaces publiques
(``product_sheet``, ``bundle``) lisent CETTE politique — résolue produit →
référence article → commerciale ; la politique article historique reste en
base (données conservées) mais n'est plus lue par les consommateurs publics.

Seule différence de fond : l'applicabilité d'un champ personnalisé
(``custom:<id>``) — les champs sont scopés sur le catalogue ARTICLE
(global / sous-ensemble / référence article). Pour une commerciale, une clé
``custom:<id>`` est admissible si le champ est applicable à AU MOINS UN des
articles liés (la synchro revalide ensuite par produit, donc par article).
"""

from __future__ import annotations

from sqlalchemy import select

from app.domain.models import CommercialReference, CommercialReferencePublicationField, Reference
from app.domain.repositories.product_field import ProductFieldRepository
from app.domain.repositories.reference_publication import ReferencePublicationRepository


class CommercialReferencePublicationRepository(ReferencePublicationRepository):
    """Politique de publication d'une référence COMMERCIALE (surfaces publiques)."""

    _FIELD_MODEL = CommercialReferencePublicationField
    _REF_MODEL = CommercialReference
    _REF_LABEL = "référence commerciale"
    _EVENT_PREFIX = "commercial_reference_publication"
    _LOG_ACTION = "commercial_reference_publication_updated"

    def _applicable_custom_ids(self, reference: CommercialReference) -> set[int]:
        """Ids des champs personnalisés ACTIFS applicables à cette commerciale.

        Union des champs applicables aux articles liés (résolution
        ``ProductFieldRepository.active_fields`` par article — réutilisée,
        jamais dupliquée). Une commerciale sans article lié n'admet que les
        champs GLOBAUX (``active_fields()`` sans portée).
        """
        field_repo = ProductFieldRepository(self.db)
        articles = self.db.scalars(
            select(Reference).where(Reference.commercial_reference_id == reference.id)
        ).all()
        if not articles:
            return {int(field["id"]) for field in field_repo.active_fields()}
        applicable: set[int] = set()
        for article in articles:
            applicable.update(
                int(field["id"])
                for field in field_repo.active_fields(
                    category_id=article.sous_ensemble_id, reference_id=article.id
                )
            )
        return applicable
