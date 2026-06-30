"""Repository principal des fiches produit (agregat QR) : facade.

Couche : infrastructure (acces MySQL). ProductRepository agrege par heritage les
mixins par concern (1 responsabilite chacun), meme API publique :
- product_query.py  : lecture / recherche / listes / compteurs
- product_write.py  : creation / upsert / mutations / expedition
- product_trash.py  : corbeille (soft-delete / restauration / purge)
- product_export.py : export
Le mapping Product->dict vit dans product_mapper.py.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.domain.repositories.base import AbstractProductRepository
from app.domain.repositories.product_query import ProductQueryMixin
from app.domain.repositories.product_write import ProductWriteMixin
from app.domain.repositories.product_trash import ProductTrashMixin
from app.domain.repositories.product_export import ProductExportMixin


class ProductRepository(
    ProductQueryMixin,
    ProductWriteMixin,
    ProductTrashMixin,
    ProductExportMixin,
    AbstractProductRepository,
):
    """Facade produit : lecture et mutation des fiches QR (voir mixins par concern)."""

    def __init__(self, db: Session) -> None:
        self.db = db
