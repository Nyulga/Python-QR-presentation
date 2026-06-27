"""Logique de sauvegarde produit partagée web/mobile (audit A09).

Les routes ``/admin/save`` (web) et ``/api/mobile/product/save`` (mobile)
dupliquaient la **validation du passage en stock** : mêmes contrôles, mêmes
messages, seule la forme de la réponse d'erreur differe (redirection HTML vs
JSON ``ApiError``).

Ce service centralise cette regle metier. Le parsing des entrees (formulaire vs
JSON) et le mapping de l'erreur vers la réponse restent propres à chaque route :
elles attrapent ``ProductStockTransitionError`` et la traduisent dans leur
format (``redirect_to`` ou ``ApiError``).

Reste hors de ce service (cf. canal A09) : le cœur ``upsert_admin`` /
``upsert_operator`` (dialecte MySQL ``ON DUPLICATE KEY UPDATE`` non testable sans
MariaDB) et le parsing spécifique plateforme.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.domain.constants import FINISHED_MANUFACTURING_STATUS, STOCK_STATUS
from app.domain.repositories import (
    QualityControlRepository,
    QualityControlRuleRepository,
)


class ProductStockTransitionError(Exception):
    """Passage en stock refusé. ``message`` est destiné à l'utilisateur final."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class ProductSaveService:
    """Règles métier communes aux sauvegardes produit web et mobile."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.quality_controls = QualityControlRepository(db)

    def resolve_stock_transition(
        self,
        *,
        serial: str,
        product_name: str,
        status_value: str,
        emplacement_input: str,
        product_category_id: int | None,
        product_family_id: int | None,
        date_fab_value: str,
        ordre_fabrication_value: str,
        old,
    ) -> str:
        """Valide une éventuelle mise en stock et renvoie le statut effectif.

        Aligne web et mobile (audit A09). Si l'intention de stock est détectée
        (statut Stock ou emplacement Stock explicitement saisi), vérifie que :
        - tous les contrôles qualité requis sont OK ;
        - la fiche de fin de fabrication a été remplie (statut courant adéquat) ;
        - date et ordre de fabrication sont renseignés.
        Lève ``ProductStockTransitionError`` sinon. Quand l'entrée demandait le
        statut ``Stock``, il est ramené à ``Fin de fabrication`` (le passage en
        stock effectif se fait via la page dédiée).
        """

        wants_stock = status_value == STOCK_STATUS or emplacement_input == STOCK_STATUS
        if not wants_stock:
            return status_value

        quality = self.quality_controls.find_by_serial(serial)
        if not QualityControlRuleRepository(self.db).product_ready_for_stock_ids(
            product_category_id or (old.sous_ensemble_id if old else None),
            product_family_id or (old.product_family_id if old else None),
            quality,
            product_name,
        ):
            raise ProductStockTransitionError(
                "Stock refuse : tous les controles qualite doivent etre termines et OK."
            )
        current_status = old.statut if old else ""
        if current_status not in {FINISHED_MANUFACTURING_STATUS, STOCK_STATUS}:
            raise ProductStockTransitionError(
                "Stock refuse : la fiche fin de fabrication doit d'abord etre remplie."
            )
        effective_date_fab = date_fab_value or (old.date_fab if old else "")
        effective_order = ordre_fabrication_value or (old.ordre_fabrication if old else "")
        if not effective_date_fab or not effective_order:
            raise ProductStockTransitionError(
                "Stock refuse : date de fabrication et ordre de fabrication sont obligatoires."
            )
        if status_value == STOCK_STATUS:
            return FINISHED_MANUFACTURING_STATUS
        return status_value
