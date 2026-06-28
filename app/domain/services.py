"""Services applicatifs.

Les services portent les regles metier reutilisees par le web et l'API mobile :
politiques de roles, generation de numeros, parsing/import CSV et scan.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from app.core.security import is_valid_serial, normalize_serial
from app.domain.constants import (
    ADMIN_ROLES,
    ADMIN_STATUSES,
    FINISHED_MANUFACTURING_STATUS,
    MISSING_ARTICLE_CHOICE,
    OPERATOR_STATUSES,
    QUALITY_IN_PROGRESS_STATUS,
    STOCK_STATUS,
    UNASSIGNED_PRODUCT,
    is_missing_article_choice,
)
from app.domain.models import Product, User
from app.domain.repositories import (
    AbstractCategoryRepository,
    AbstractProductAlertRepository,
    AbstractProductFieldRepository,
    AbstractProductLogger,
    AbstractProductRepository,
    product_dict,
)


def build_serial_url(
    serial: str,
    base_url: str,
    template: str,
    *,
    mirror_base_url: str = "",
) -> str:
    """Construit le lien QR sans executer de contenu utilisateur."""

    clean_serial = normalize_serial(serial)
    clean_base_url = str(base_url or "").rstrip("/")
    clean_mirror_base_url = str(mirror_base_url or "").rstrip("/")
    clean_template = (template or "{mirror_base_url}/product?sn={serial_url}").strip()
    values = {
        "base_url": clean_base_url,
        "mirror_base_url": clean_mirror_base_url,
        "serial": clean_serial,
        "serial_url": quote(clean_serial),
    }
    try:
        return clean_template.format_map(values)
    except (KeyError, ValueError):
        return "{mirror_base_url}/product?sn={serial_url}".format_map(values)


@dataclass(frozen=True)
class RolePolicy:
    """Strategie de droits selon le role connecte."""

    role: str

    @property
    def is_admin(self) -> bool:
        return self.role in ADMIN_ROLES

    def statuses(self) -> list[str]:
        return list(ADMIN_STATUSES if self.is_admin else OPERATOR_STATUSES)

    def categories(self, repository: AbstractCategoryRepository) -> list[str]:
        return repository.selectable_categories()


class SerialService:
    """Generation deterministe des numeros de serie QR."""

    START_RE = re.compile(r"^(?P<static>[A-Z0-9_-]*?)(?P<number>\d+)$")

    def __init__(self, products: AbstractProductRepository) -> None:
        self.products = products

    @classmethod
    def split_start(cls, start_raw: str) -> tuple[str, int, int]:
        value = normalize_serial(start_raw)
        match = cls.START_RE.fullmatch(value)
        if not match:
            raise ValueError("serial start must end with digits")

        number_raw = match.group("number")
        number = int(number_raw)
        if number < 1:
            raise ValueError("serial start must be greater than zero")

        return match.group("static"), number, len(number_raw)

    def next_parts(
        self,
        prefix: str,
        separator: str,
        preferred_width: int = 7,
        default_start: int = 1,
        start_static: str = "",
    ) -> dict[str, Any]:
        maximum = 0
        width = max(1, preferred_width)
        start_static = normalize_serial(start_static)
        serial_prefix = f"{prefix}{separator}{start_static}"

        for serial in self.products.serials_by_prefix(serial_prefix):
            number = serial[len(serial_prefix) :]
            same_format = len(number) == width
            overflow_format = len(number) > width and not number.startswith("0")
            if number.isdigit() and (same_format or overflow_format):
                maximum = max(maximum, int(number))

        next_number = max(maximum + 1, default_start)
        number_raw = str(next_number).zfill(width)
        raw = f"{start_static}{number_raw}"
        return {
            "number": next_number,
            "width": len(number_raw),
            "raw": raw,
            "preview": f"{prefix}{separator}{raw}",
            "start_static": start_static,
        }

    def build_range(self, prefix: str, separator: str, start_raw: str, quantity: int) -> list[str]:
        start_static, start, width = self.split_start(start_raw)
        return [
            f"{prefix}{separator}{start_static}{str(start + index).zfill(width)}"
            for index in range(quantity)
        ]


class ProductCatalogService:
    """Gestion des classes metier rattachees aux produits."""

    def __init__(
        self,
        categories: AbstractCategoryRepository,
        fields: AbstractProductFieldRepository,
        logger: AbstractProductLogger,
    ) -> None:
        self.categories = categories
        self.fields = fields
        self.logger = logger

    def save_product_categories(self, form: Any, user: User) -> dict[str, Any]:
        result: dict[str, Any] = {
            "new_family": False,
            "renamed_families": 0,
            "renamed_products": 0,
            "new_category": False,
            "deleted": 0,
            "blocked": [],
        }
        for raw_id in form.getlist("family_id[]"):
            family_id = self._to_int(raw_id)
            if not family_id:
                continue
            if self.categories.rename_family(
                family_id,
                str(form.get(f"family_name_{family_id}", "")).strip(),
            ):
                result["renamed_families"] += 1

        new_family = str(form.get("new_family_name", "")).strip()
        if new_family:
            self.categories.add_family(new_family)
            result["new_family"] = True

        for raw_id in form.getlist("category_id[]"):
            category_id = self._to_int(raw_id)
            if not category_id:
                continue
            result["renamed_products"] += self.categories.rename(
                category_id,
                str(form.get(f"category_name_{category_id}", "")).strip(),
                self._to_int(form.get(f"category_family_id_{category_id}", "0")),
            )

        new_category = str(form.get("new_category_name", "")).strip()
        if new_category:
            self.categories.add(
                new_category,
                self._to_int(form.get("new_category_family_id", "0")),
            )
            result["new_category"] = True

        # Ajout contextuel par Produit : chaque volet du referentiel poste un champ
        # new_category_name_{family_id}, qui cree le sous-ensemble directement
        # rattache au Produit selectionne (les champs vides des autres volets sont ignores).
        for family in self.categories.family_rows():
            family_id = self._to_int(family.get("id"))
            if not family_id:
                continue
            pane_new = str(form.get(f"new_category_name_{family_id}", "")).strip()
            if pane_new:
                self.categories.add(pane_new, family_id)
                result["new_category"] = True

        self.logger.log(user, "*", "product_categories_updated", None, result)
        return result

    def delete_product_family(self, family_id: int, user: User) -> dict[str, Any]:
        deleted, family_name, usage_count = self.categories.delete_family_unused(family_id)
        result = {
            "deleted": deleted,
            "label": family_name,
            "usage_count": usage_count,
        }
        if deleted:
            self.logger.log(
                user,
                "*",
                "product_family_deleted",
                {"family": family_name},
                None,
            )
        return result

    def delete_product_category(self, category_id: int, user: User) -> dict[str, Any]:
        deleted, category_name, usage_count = self.categories.delete_unused(category_id)
        result = {
            "deleted": deleted,
            "label": category_name,
            "usage_count": usage_count,
        }
        if deleted:
            self.logger.log(
                user,
                "*",
                "product_category_deleted",
                {"category": category_name},
                None,
            )
        return result

    def save_attribute_classes(self, form: Any, user: User) -> int:
        updates: list[dict[str, Any]] = []
        for raw_id in form.getlist("field_id[]"):
            field_id = self._to_int(raw_id)
            if not field_id:
                continue
            updates.append(
                {
                    "id": field_id,
                    "label": str(form.get(f"field_label_{field_id}", "")).strip(),
                    "field_type": "select",
                    "options_text": self._options_text(form, field_id),
                    "sort_order": self._to_int(form.get(f"field_order_{field_id}", "0")),
                    # v2.2.0 : la visibilité sur la fiche interne redevient un choix
                    # (bascule de la maquette). `is_active` = champ affiché sur la fiche
                    # ET exigé aux étapes logistique/fin de fabrication. La bascule est
                    # portée par un input caché `field_active_<id>` (1/0) synchronisé en JS ;
                    # par sécurité, valeur absente => visible (on ne masque pas par accident).
                    # `show_in_table` reste ON : l'affichage des colonnes se règle dans l'onglet Produits.
                    "is_active": self._is_truthy(form.get(f"field_active_{field_id}", "1")),
                    "show_in_table": True,
                    "entry_stage": str(form.get(f"field_entry_stage_{field_id}", "general")).strip(),
                }
            )

        changed = self.fields.update_fields(updates)
        new_label = str(form.get("new_field_label", "")).strip()
        if new_label:
            new_options = str(form.get("new_field_options", "")).strip()
            # Portée (v2.17.0) : new_field_category_id présent => champ spécifique à
            # ce sous-ensemble ; absent/0 => global. Même logique d'étape dans les
            # deux cas (general / production / logistique).
            new_category_id = self._to_int(form.get("new_field_category_id", "0")) or None
            self.fields.add(
                new_label,
                self._to_int(form.get("new_field_order", "0")),
                user,
                "select",
                new_options,
                # v2.2.0 : visibilité fiche interne (is_active) choisie à la création
                # via `new_field_active` (par défaut visible). show_in_table reste ON
                # (colonnes gérées dans l'onglet Produits).
                self._is_truthy(form.get("new_field_active", "1")),
                True,
                str(form.get("new_field_entry_stage", "general")).strip(),
                new_category_id,
            )
            changed += 1

        self.logger.log(
            user,
            "*",
            "product_classes_updated",
            None,
            {"changed": changed, "new_class": bool(new_label)},
        )
        return changed

    def delete_attribute_class(self, field_id: int, user: User) -> dict[str, Any]:
        deleted, label, usage_count = self.fields.delete_unused(field_id)
        result = {
            "deleted": deleted,
            "label": label,
            "usage_count": usage_count,
        }
        if deleted:
            self.logger.log(
                user,
                "*",
                "product_class_deleted",
                {"field_id": field_id, "label": label},
                None,
            )
        return result

    @staticmethod
    def _to_int(value: Any) -> int:
        try:
            return int(str(value or "0").strip() or "0")
        except ValueError:
            return 0

    @staticmethod
    def _is_truthy(value: Any) -> bool:
        """Interprète une bascule de formulaire (input caché 1/0)."""
        return str(value or "").strip().lower() not in ("", "0", "false", "off", "no")

    @staticmethod
    def _options_text(form: Any, field_id: int) -> str:
        options: list[str] = []
        for raw_value in form.getlist(f"field_option_{field_id}[]"):
            value = str(raw_value or "").strip()
            if value:
                options.append(value)
        new_value = str(form.get(f"field_new_option_{field_id}", "")).strip()
        if new_value:
            options.append(new_value)
        return "\n".join(options)


class CsvParser:
    """Parseur CSV tolerant virgule/point-virgule avec entetes normalisees."""

    HEADER_ALIASES = {
        "serial": ("serial", "numero", "numero_serie"),
        "produit": ("produit", "product"),
        "statut": ("statut", "status"),
        "client": ("client",),
        "date_fab": ("date_fab", "date"),
        "commentaire": ("commentaire", "comment"),
    }

    def parse(self, csv_text: str, default_product: str = "") -> list[dict[str, str]]:
        csv_text = csv_text.lstrip("\ufeff")
        sample = csv_text[:4096]
        dialect = csv.excel
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;")
        except csv.Error:
            dialect.delimiter = "," if sample.count(",") >= sample.count(";") else ";"

        reader = csv.reader(io.StringIO(csv_text), dialect)
        try:
            header = next(reader)
        except StopIteration:
            return []

        columns = [self._normalize_header(column) for column in header]
        items: list[dict[str, str]] = []

        for row in reader:
            if not row or not "".join(row).strip():
                continue
            data = {
                column: str(row[index]).strip() if index < len(row) else ""
                for index, column in enumerate(columns)
                if column
            }
            items.append(
                {
                    "serial": self._first(data, self.HEADER_ALIASES["serial"]),
                    "produit": self._first(data, self.HEADER_ALIASES["produit"]) or default_product,
                    "statut": self._first(data, self.HEADER_ALIASES["statut"]) or "Stock",
                    "client": self._first(data, self.HEADER_ALIASES["client"]),
                    "date_fab": self._first(data, self.HEADER_ALIASES["date_fab"]),
                    "commentaire": self._first(data, self.HEADER_ALIASES["commentaire"]),
                }
            )

        return items

    @staticmethod
    def _normalize_header(header: str) -> str:
        return header.lstrip("\ufeff").strip().lower().replace(" ", "_").replace("-", "_").replace(".", "_")

    @staticmethod
    def _first(data: dict[str, str], keys: tuple[str, ...]) -> str:
        for key in keys:
            value = data.get(key, "")
            if value:
                return value
        return ""


class ProductImportService:
    """Import CSV et sauvegarde de scans partagees web/mobile."""

    def __init__(
        self,
        products: AbstractProductRepository,
        categories: AbstractCategoryRepository,
        logger: AbstractProductLogger,
        alerts: AbstractProductAlertRepository | None = None,
    ) -> None:
        self.products = products
        self.categories = categories
        self.logger = logger
        self.alerts = alerts
        self.parser = CsvParser()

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
        policy = RolePolicy(user.role)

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
        if not policy.is_admin and product_name == UNASSIGNED_PRODUCT:
            return {
                "status": "rejected",
                "serial": serial,
                "message": "Produit non autorise pour ce role.",
            }

        status = str(item.get("statut", "")).strip() or QUALITY_IN_PROGRESS_STATUS
        if status in {FINISHED_MANUFACTURING_STATUS, STOCK_STATUS}:
            status = QUALITY_IN_PROGRESS_STATUS

        if policy.is_admin:
            self.products.upsert_admin(
                {
                    "serial": serial,
                    "produit": product_name,
                    "sous_ensemble_id": resolved_category_id,
                    "product_family_id": resolved_family_id,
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


def scan_status_payload(product: Product | None, serial: str, user: User | None = None) -> dict[str, Any]:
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

    next_action = "quality_control"
    response = {
        "status": "already_assigned",
        "message": "Produit deja affecte",
        "product": payload,
        "next_action": next_action,
    }
    if user:
        response["user"] = user.username
    return response
