"""Repository des bundles logistiques (regroupement de produits + n^o de serie + QR)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.constants import BUNDLE_SERIAL_PREFIX
from app.domain.models import Bundle, BundleItem, Category, Product, ProductFamily, utc_now
from app.domain.repositories.document_counter import DocumentCounterRepository


class BundleRepository:
    SERIAL_PREFIX = BUNDLE_SERIAL_PREFIX

    def __init__(self, db: Session) -> None:
        self.db = db

    def _next_serial(self) -> str:
        # Durcissement C1 : numero reserve par compteur monotone verrouille
        # (``SELECT ... FOR UPDATE``), plus de ``COUNT(*)+1`` reutilisable.
        return DocumentCounterRepository(self.db).reserve_next_serial("bundle")

    def create_bundle(self, product_serials: list[str], label: str, user) -> Bundle | None:
        # Import paresseux : un import au niveau module passerait par
        # app.domain.services.__init__ (qui réimporte app.domain.repositories)
        # pendant l'init du package repositories → import circulaire.
        from app.domain.services.public_token import generate_public_token

        clean = list(
            dict.fromkeys(str(s or "").strip() for s in product_serials if str(s or "").strip())
        )
        if not clean:
            return None
        bundle = Bundle(
            serial=self._next_serial(),
            # LOT 4b : jeton opaque attribué dès la création (clé d'accès QR
            # publique du bundle, jamais le numéro BDL).
            public_token=generate_public_token(),
            label=str(label or "").strip()[:150] or None,
            created_by_user_id=user.id,
            created_by_username=user.username,
            created_at=utc_now(),
        )
        self.db.add(bundle)
        self.db.flush()
        for product_serial in clean:
            self.db.add(
                BundleItem(bundle_id=bundle.id, product_serial=product_serial, created_at=utc_now())
            )
        self.db.flush()
        return bundle

    def product_serials(self, bundle_serial: str) -> list[str]:
        """Numéros de série des produits d'un bundle (ordre d'ajout)."""
        clean = str(bundle_serial or "").strip()
        if not clean:
            return []
        rows = self.db.execute(
            select(BundleItem.product_serial)
            .join(Bundle, Bundle.id == BundleItem.bundle_id)
            .where(Bundle.serial == clean)
            .order_by(BundleItem.id.asc())
        ).scalars()
        return [str(s or "").strip() for s in rows if str(s or "").strip()]

    def stock_bundles(self, limit: int = 200) -> list[dict[str, Any]]:
        """Bundles **expédiables** : au moins un produit non encore expédié.

        Sert au sélecteur de bundles du bon de livraison en Logistique (v2.52.0).
        Renvoie serial, label et le nombre de produits en attente d'expédition
        (statut ≠ « Expédié »). Les bundles entièrement expédiés sont exclus.
        """
        from app.domain.constants import SHIPPED_STATUS

        safe_limit = max(1, min(int(limit or 200), 500))
        shippable = (
            select(BundleItem.bundle_id, func.count().label("n"))
            .join(
                Product,
                func.trim(Product.serial) == func.trim(BundleItem.product_serial),
            )
            .where(Product.deleted_at.is_(None), Product.statut != SHIPPED_STATUS)
            .group_by(BundleItem.bundle_id)
            .subquery()
        )
        rows = self.db.execute(
            select(Bundle.serial, Bundle.label, shippable.c.n)
            .join(shippable, shippable.c.bundle_id == Bundle.id)
            .where(shippable.c.n > 0)
            .order_by(Bundle.id.desc())
            .limit(safe_limit)
        ).all()
        return [
            {"serial": serial, "label": label or "", "count": int(n or 0)}
            for serial, label, n in rows
        ]

    def public_token_for(self, serial: str) -> str:
        """Retourne le jeton opaque public d'un bundle (ou "" si absent).

        Utilisé pour construire le lien QR du bundle (`/b/{token}`). Vide pour un
        bundle hérité non backfillé.
        """
        clean = str(serial or "").strip()
        if not clean:
            return ""
        token = self.db.scalar(
            select(Bundle.public_token).where(Bundle.serial == clean).limit(1)
        )
        return str(token or "")

    def serial_for_public_token(self, public_token: str) -> str | None:
        """Résout un jeton opaque → numéro de bundle (BDL…). ``None`` si inconnu."""
        clean = str(public_token or "").strip()
        if not clean:
            return None
        return self.db.scalar(
            select(Bundle.serial).where(Bundle.public_token == clean).limit(1)
        )

    def list_bundles(self, limit: int = 200) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit or 200), 500))
        counts = dict(
            self.db.execute(
                select(BundleItem.bundle_id, func.count())
                .group_by(BundleItem.bundle_id)
            ).all()
        )
        rows = self.db.scalars(
            select(Bundle).order_by(Bundle.id.desc()).limit(safe_limit)
        ).all()
        return [
            {
                "id": bundle.id,
                "serial": bundle.serial,
                "label": bundle.label or "",
                "item_count": int(counts.get(bundle.id, 0)),
                "created_by": bundle.created_by_username or "",
                "created_at": bundle.created_at,
            }
            for bundle in rows
        ]

    def delete_bundle(self, serial: str) -> dict[str, Any] | None:
        """Supprime un bundle et ses items. Ne touche pas aux produits (ils restent
        a leur statut/emplacement courant, p.ex. Expedie). Renvoie un resume du
        bundle supprime ou None s'il est introuvable."""
        bundle = self.db.scalar(select(Bundle).where(Bundle.serial == str(serial or "").strip()))
        if bundle is None:
            return None
        item_count = int(
            self.db.scalar(
                select(func.count()).select_from(BundleItem).where(BundleItem.bundle_id == bundle.id)
            )
            or 0
        )
        info = {"id": bundle.id, "serial": bundle.serial, "label": bundle.label or "", "item_count": item_count}
        self.db.query(BundleItem).filter(BundleItem.bundle_id == bundle.id).delete(synchronize_session=False)
        self.db.delete(bundle)
        self.db.flush()
        return info

    def find_by_serial(self, serial: str) -> dict[str, Any] | None:
        bundle = self.db.scalar(select(Bundle).where(Bundle.serial == str(serial or "").strip()))
        if bundle is None:
            return None
        rows = self.db.execute(
            select(
                BundleItem.product_serial,
                Product.produit,
                Category.nom.label("category_name"),
                Product.statut,
                Product.emplacement,
                Product.date_fab,
                Product.ordre_fabrication,
                ProductFamily.name.label("family_name"),
                Product.product_family_id,
            )
            .outerjoin(Product, func.trim(Product.serial) == func.trim(BundleItem.product_serial))
            .outerjoin(ProductFamily, Product.product_family_id == ProductFamily.id)
            .outerjoin(Category, Product.sous_ensemble_id == Category.id)
            .where(BundleItem.bundle_id == bundle.id)
            .order_by(BundleItem.id.asc())
        ).all()
        items = [
            {
                "serial": product_serial,
                "produit": category_name or produit or "",
                "statut": statut or "",
                "emplacement": emplacement or "",
                "date_fab": date_fab or "",
                "ordre_fabrication": ordre_fabrication or "",
                "product_family": family_name or "",
                "product_family_id": family_id,
            }
            for (
                product_serial,
                produit,
                category_name,
                statut,
                emplacement,
                date_fab,
                ordre_fabrication,
                family_name,
                family_id,
            ) in rows
        ]
        return {
            "id": bundle.id,
            "serial": bundle.serial,
            "label": bundle.label or "",
            "commentaire": bundle.commentaire or "",
            "created_by": bundle.created_by_username or "",
            "created_at": bundle.created_at,
            "items": items,
            "item_count": len(items),
        }
