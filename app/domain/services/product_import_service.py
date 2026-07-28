"""Service d import (CSV) et de sauvegarde de scans, partage web/mobile."""

from __future__ import annotations

from typing import Any

from app.core.security import is_valid_serial, normalize_serial
from app.domain.constants import (
    FINISHED_MANUFACTURING_STATUS,
    MANUFACTURING_SHEET_STATUS,
    MISSING_ARTICLE_CHOICE,
    NON_CONFORMING_STATUS,
    QUALITY_IN_PROGRESS_STATUS,
    SHIPPED_STATUS,
    STOCK_LOCATION,
    UNASSIGNED_PRODUCT,
    is_missing_article_choice,
)
from app.domain.models import Product, User
from app.domain.repositories import (
    AbstractCategoryRepository,
    AbstractProductAlertRepository,
    AbstractProductLogger,
    AbstractProductRepository,
    product_dict,
)
from app.domain.services.csv_parser import CsvParser


class ProductImportService:
    """Import CSV et sauvegarde de scans partagees web/mobile."""

    def __init__(
        self,
        products: AbstractProductRepository,
        categories: AbstractCategoryRepository,
        logger: AbstractProductLogger,
        alerts: AbstractProductAlertRepository | None = None,
        *,
        can_create_products: bool = False,
    ) -> None:
        self.products = products
        self.categories = categories
        self.logger = logger
        self.alerts = alerts
        self.parser = CsvParser()
        # RBAC (1.42.0) : « agit en administrateur des produits » se décide sur la
        # permission ``produits.creer``, résolue par l'APPELANT (couche
        # présentation, seule à disposer du contexte de requête) — et non plus sur
        # le NOM du rôle (``RolePolicy.is_admin`` → ``ADMIN_ROLES``), qui excluait
        # tout rôle sur mesure. Défaut ``False`` = le moins permissif : un appelant
        # qui omet le drapeau n'obtient PAS les droits d'administration.
        self.can_create_products = can_create_products

    def parse_csv(self, csv_text: str, default_product: str = "") -> list[dict[str, str]]:
        return self.parser.parse(csv_text, default_product)

    def import_items(
        self,
        items: list[dict[str, Any]],
        user: User,
        create_action: str,
        update_action: str | None = None,
    ) -> dict[str, Any]:
        results: list[dict[str, Any]] = []
        saved = 0
        seen: set[str] = set()

        for item in items:
            serial = normalize_serial(item.get("serial", ""))
            if not serial:
                results.append({"status": "rejected", "serial": "", "message": "Numero vide."})
                continue
            if serial in seen:
                results.append(
                    {"status": "rejected", "serial": serial, "message": "Doublon dans le CSV."}
                )
                continue
            seen.add(serial)
            item["serial"] = serial
            result = self.save_scan_item(item, user, create_action, update_action)
            results.append(result)
            if result.get("status") == "saved":
                saved += 1

        return {
            "total": len(items),
            "saved": saved,
            "rejected": len(results) - saved,
            "results": results,
        }

    def save_scan_item(
        self,
        item: dict[str, Any],
        user: User,
        create_action: str,
        update_action: str | None = None,
    ) -> dict[str, Any]:
        serial = normalize_serial(item.get("serial", ""))

        if not serial:
            return {"status": "rejected", "serial": "", "message": "Numero vide."}
        if not is_valid_serial(serial):
            return {"status": "rejected", "serial": serial, "message": "Numero invalide."}
        old = self.products.find_any_by_serial(serial)
        old_snapshot = product_dict(old) if old else None
        if old and old.deleted_at is not None:
            return {
                "status": "rejected",
                "serial": serial,
                "message": "Numero dans la corbeille. Restaure-le avant modification.",
            }
        if old and old.produit != UNASSIGNED_PRODUCT:
            return {"status": "rejected", "serial": serial, "message": "Produit deja affecte."}

        raw_category_id = (
            item.get("sous_ensemble_id")
            or item.get("product_category_id")
            or item.get("category_id")
        )
        try:
            category_id = int(str(raw_category_id or "0").strip() or "0")
        except ValueError:
            category_id = 0
        category = self.categories.resolve_category(category_id, str(item.get("produit", "")).strip())
        product_name = str(category["nom"] if category else item.get("produit", "")).strip()
        resolved_category_id = int(category["id"]) if category else None
        resolved_family_id = None
        if category:
            candidate_family_id = int(category["family_id"] or 0)
            resolved_family_id = candidate_family_id or None
        if not product_name:
            return {"status": "rejected", "serial": serial, "message": "Produit requis."}
        if is_missing_article_choice(product_name):
            if self.alerts:
                self.alerts.create_missing_article(
                    serial,
                    user,
                    MISSING_ARTICLE_CHOICE,
                    str(item.get("commentaire", "")).strip(),
                )
            self.logger.log(
                user,
                serial,
                "missing_article_alert",
                old_snapshot,
                {"requested": MISSING_ARTICLE_CHOICE},
            )
            return {
                "status": "alerted",
                "serial": serial,
                "message": "Alerte envoyee aux administrateurs. Aucun controle qualite demande.",
            }
        if not self.can_create_products and product_name == UNASSIGNED_PRODUCT:
            return {
                "status": "rejected",
                "serial": serial,
                "message": "Produit non autorise pour ce role.",
            }

        status = str(item.get("statut", "")).strip() or QUALITY_IN_PROGRESS_STATUS
        if status == FINISHED_MANUFACTURING_STATUS:
            status = QUALITY_IN_PROGRESS_STATUS

        if self.can_create_products:
            self.products.upsert_admin(
                {
                    "serial": serial,
                    "produit": product_name,
                    "sous_ensemble_id": resolved_category_id,
                    "product_family_id": resolved_family_id,
                    # Alignement mobile (v1.1.0) : persiste la référence choisie à
                    # l'affectation de lot → le QC peut résoudre les règles propres à
                    # la référence. Rétrocompatible (client sans reference_id → None,
                    # comportement inchangé ; parsing/validation dans _assignment_values).
                    "reference_id": item.get("reference_id"),
                    "statut": status,
                    "client": str(item.get("client", "")).strip(),
                    "date_fab": str(item.get("date_fab", "")).strip(),
                    "ordre_fabrication": str(item.get("ordre_fabrication", "")).strip(),
                    "commentaire": str(item.get("commentaire", "")).strip(),
                    "updated_by": user.username,
                    "user_id": user.id,
                }
            )
        else:
            self.products.upsert_operator(
                {
                    "serial": serial,
                    "produit": product_name,
                    "sous_ensemble_id": resolved_category_id,
                    "product_family_id": resolved_family_id,
                    "reference_id": item.get("reference_id"),  # alignement mobile (v1.1.0), cf. dict admin
                    "statut": status,
                    "date_fab": str(item.get("date_fab", "")).strip(),
                    "ordre_fabrication": str(item.get("ordre_fabrication", "")).strip(),
                    "commentaire": str(item.get("commentaire", "")).strip(),
                    "updated_by": user.username,
                    "user_id": user.id,
                }
            )

        self.products.db.flush()
        self.products.db.expire_all()
        new = self.products.find_active_by_serial(serial)
        action = update_action if old and update_action else create_action
        self.logger.log(user, serial, action, old_snapshot, new)
        return {
            "status": "saved",
            "serial": serial,
            "message": "Importe.",
            "product": product_dict(new),
        }


def scan_status_payload(
    product: Product | None,
    serial: str,
    user: User | None = None,
    *,
    can_create_rma: bool = False,
    can_edit_rma: bool = False,
) -> dict[str, Any]:
    """Construit le payload de statut utilise par le scan web et mobile."""

    if product is None:
        return {"status": "new", "message": "Numero inconnu", "serial": serial}

    if product.deleted_at is not None:
        return {"status": "trashed", "message": "Numero present dans la corbeille", "serial": serial}

    payload = product_dict(product) or {}
    if product.produit == UNASSIGNED_PRODUCT:
        return {
            "status": "unassigned",
            "message": "Numero connu mais non affecte",
            "product": payload,
            "next_action": "assign_product",
        }

    # Routage du scan selon l'AVANCEMENT (statut), pas systematiquement vers le
    # controle qualite : apres un QC OK le statut passe a "Fiche de fin de fab",
    # donc un re-scan doit renvoyer vers la FIN DE FAB (et non refaire le QC).
    # Aligne sur la logique next_action du dashboard.
    statut = (product.statut or "").strip()
    emplacement = (product.emplacement or "").strip()
    if statut == NON_CONFORMING_STATUS:
        next_action = "non_conforming"
    elif statut == SHIPPED_STATUS:
        next_action = "view_product"
    elif statut == FINISHED_MANUFACTURING_STATUS:
        next_action = "move_to_stock" if emplacement != STOCK_LOCATION else "view_product"
    elif statut == MANUFACTURING_SHEET_STATUS:
        next_action = "manufacturing_sheet"
    else:
        next_action = "quality_control"
    response = {
        "status": "already_assigned",
        "message": "Produit deja affecte",
        "product": payload,
        "next_action": next_action,
    }
    # Addendum C4 (décision PO 2026-07-18) : un produit EXPÉDIÉ peut être retourné
    # en SAV depuis l'écran de scan unique. Champ ADDITIF, ignoré par l'APK 1.1.2 ;
    # ``next_action`` reste ``view_product`` (aucune valeur existante ne change).
    # La transition Expédié → SAV passe par le batch de statut (target=return_sav).
    if statut == SHIPPED_STATUS:
        response["secondary_actions"] = ["return_sav"]
    # C4bis (décision PO 2026-07-23) : un produit EN STOCK (fabriqué + emplacement
    # Stock, le cas qui donne aujourd'hui ``next_action = view_product``) peut être
    # EXPÉDIÉ depuis l'écran de scan unique. Champ ADDITIF, ignoré par les APK
    # 1.1.2/1.2.0 ; ``next_action`` reste ``view_product`` (aucune valeur existante
    # ne change). L'APK 1.2.1 route vers l'assemblage d'un bon de livraison
    # (``bundle/create`` + ``ship``). Mutuellement exclusif avec return_sav : un
    # produit est en stock OU expédié, jamais les deux — on garde une LISTE.
    elif statut == FINISHED_MANUFACTURING_STATUS and emplacement == STOCK_LOCATION:
        response["secondary_actions"] = ["ship"]
    # Lot S6 : gestes RMA additifs sur tout produit actif et affecté. Chaque
    # action est annoncée seulement si le rôle possède la permission exacte de
    # sa route ; elles s'ajoutent à return_sav/ship sans les écraser.
    secondary_actions = list(response.get("secondary_actions", []))
    if can_create_rma:
        secondary_actions.append("rma_create_case")
    if can_edit_rma:
        secondary_actions.append("rma_add_to_case")
    if secondary_actions:
        response["secondary_actions"] = secondary_actions
    if user:
        response["user"] = user.username
    return response
