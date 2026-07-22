"""Catalogue client : listes Produits / Bons de livraison (Lot 4 espace client).

Couche : application (SRP spec §14 — ``PortalCatalogService``). Combine les
droits d'accès ACTIFS de l'entreprise (``portal_asset_access``) avec les
lecteurs MIROIR (``app/domain/public_mirror.py``, Lots 3/4, injectés) : la
SEULE source d'assets visibles est ``list_for_organization`` — aucune requête
ne part jamais d'une série fournie par le client (anti-énumération, même
principe que ``PortalAssetAccessService``).

Tri / filtre / pagination sont appliqués ICI, en mémoire, sur les colonnes
DÉJÀ publiées par la synchro miroir (liste blanche) — jamais sur une colonne
absente du payload. Aucune écriture : ce service est un pur agrégat de
lecture, pas de transaction.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.core.security import normalize_serial
from app.domain.portal.ports import PortalAssetAccessRepositoryPort
from app.domain.portal.rules import ASSET_TYPE_BUNDLE, ASSET_TYPE_PRODUCT

DEFAULT_PAGE_SIZE = 50


@dataclass(frozen=True, slots=True)
class CatalogColumn:
    key: str
    label: str


@dataclass(frozen=True, slots=True)
class ProductRow:
    portal_asset_id: str
    values: dict[str, str]


@dataclass(frozen=True, slots=True)
class ProductListResult:
    columns: list[CatalogColumn] = field(default_factory=list)
    rows: list[ProductRow] = field(default_factory=list)
    total: int = 0
    page: int = 1
    total_pages: int = 1
    sort: str = ""
    direction: str = "asc"
    search: str = ""


@dataclass(frozen=True, slots=True)
class DeliveryNoteRow:
    serial: str
    header: dict[str, str]
    accessible_line_count: int


@dataclass(frozen=True, slots=True)
class DeliveryNoteListResult:
    columns: list[CatalogColumn] = field(default_factory=list)
    rows: list[DeliveryNoteRow] = field(default_factory=list)
    total: int = 0
    page: int = 1
    total_pages: int = 1
    sort: str = ""
    direction: str = "asc"
    search: str = ""


def _paginate(count: int, page: int, page_size: int) -> tuple[int, int]:
    """Borne la page demandée : renvoie ``(page, total_pages)`` valides."""
    total_pages = max(1, (count + page_size - 1) // page_size) if count else 1
    clean_page = page if page >= 1 else 1
    clean_page = min(clean_page, total_pages)
    return clean_page, total_pages


def _direction(raw: str) -> str:
    return "desc" if str(raw or "").strip().lower() == "desc" else "asc"


class PortalCatalogService:
    """Listes Produits / BL de l'entreprise connectée (tri/filtre/pagination serveur)."""

    def __init__(
        self,
        access: PortalAssetAccessRepositoryPort,
        *,
        read_products: Callable[[set[str]], list[dict[str, Any]]],
        read_delivery_notes: Callable[[set[str]], list[dict[str, Any]]],
        read_delivery_note_detail: Callable[[str, set[str]], dict[str, Any] | None],
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> None:
        self._access = access
        self._read_products = read_products
        self._read_delivery_notes = read_delivery_notes
        self._read_delivery_note_detail = read_delivery_note_detail
        self._page_size = page_size

    def _accessible_product_serials(self, organization_id: int) -> dict[str, str]:
        """``normalized_serial -> portal_asset_id`` des droits produit ACTIFS."""
        rows = self._access.list_for_organization(organization_id, active_only=True)
        return {
            row.normalized_serial: row.portal_asset_id
            for row in rows
            if row.asset_type == ASSET_TYPE_PRODUCT
        }

    def _accessible_bundle_serials(self, organization_id: int) -> dict[str, str]:
        """``normalized_serial -> portal_asset_id`` des droits bundle ACTIFS."""
        rows = self._access.list_for_organization(organization_id, active_only=True)
        return {
            row.normalized_serial: row.portal_asset_id
            for row in rows
            if row.asset_type == ASSET_TYPE_BUNDLE
        }

    # ------------------------------------------------------------- Produits

    def list_products(
        self,
        organization_id: int,
        *,
        search: str = "",
        sort: str = "",
        direction: str = "asc",
        page: int = 1,
    ) -> ProductListResult:
        accessible = self._accessible_product_serials(organization_id)
        direction = _direction(direction)
        search = str(search or "").strip()
        if not accessible:
            return ProductListResult(sort=sort, direction=direction, search=search)

        products = self._read_products(set(accessible))

        columns: list[CatalogColumn] = []
        seen_keys: set[str] = set()
        for product in products:
            for descriptor in product.get("visible_fields") or []:
                key = str(descriptor.get("key") or "")
                if key and key not in seen_keys:
                    seen_keys.add(key)
                    columns.append(CatalogColumn(key=key, label=str(descriptor.get("label") or key)))
        column_keys = {c.key for c in columns}

        rows: list[ProductRow] = []
        for product in products:
            serial = str(product.get("serial") or "")
            portal_asset_id = accessible.get(serial)
            if portal_asset_id is None:
                continue  # défensif : la jointure ne rend que des séries demandées
            values = {
                key: str(value)
                for key, value in dict(product.get("values") or {}).items()
                if key in column_keys
            }
            rows.append(ProductRow(portal_asset_id=portal_asset_id, values=values))

        if search:
            term = search.lower()
            rows = [row for row in rows if term in " ".join(row.values.values()).lower()]

        sort_key = sort if sort in column_keys else ("serial" if "serial" in column_keys else "")
        if sort_key:
            rows.sort(key=lambda row: row.values.get(sort_key, "").lower(), reverse=(direction == "desc"))

        total = len(rows)
        clean_page, total_pages = _paginate(total, page, self._page_size)
        start = (clean_page - 1) * self._page_size
        page_rows = rows[start : start + self._page_size]
        return ProductListResult(
            columns=columns,
            rows=page_rows,
            total=total,
            page=clean_page,
            total_pages=total_pages,
            sort=sort_key,
            direction=direction,
            search=search,
        )

    # -------------------------------------------------------- Bons de livraison

    def list_delivery_notes(
        self,
        organization_id: int,
        *,
        search: str = "",
        sort: str = "",
        direction: str = "asc",
        page: int = 1,
    ) -> DeliveryNoteListResult:
        accessible = self._accessible_product_serials(organization_id)
        direction = _direction(direction)
        search = str(search or "").strip()
        if not accessible:
            return DeliveryNoteListResult(sort=sort, direction=direction, search=search)

        notes = self._read_delivery_notes(set(accessible))

        columns: list[CatalogColumn] = []
        seen_keys: set[str] = set()
        for note in notes:
            for descriptor in note.get("header_fields") or []:
                key = str(descriptor.get("key") or "")
                if key and key not in seen_keys:
                    seen_keys.add(key)
                    columns.append(CatalogColumn(key=key, label=str(descriptor.get("label") or key)))
        column_keys = {c.key for c in columns}

        rows: list[DeliveryNoteRow] = []
        for note in notes:
            header = {
                str(item.get("key") or ""): str(item.get("value") or "")
                for item in (note.get("header_fields") or [])
                if str(item.get("key") or "") in column_keys
            }
            rows.append(
                DeliveryNoteRow(
                    serial=str(note.get("serial") or ""),
                    header=header,
                    accessible_line_count=int(note.get("accessible_line_count") or 0),
                )
            )

        if search:
            term = search.lower()
            rows = [
                row
                for row in rows
                if term in row.serial.lower() or term in " ".join(row.header.values()).lower()
            ]

        sort_key = sort if sort in column_keys else ""
        if sort_key:
            rows.sort(key=lambda row: row.header.get(sort_key, "").lower(), reverse=(direction == "desc"))
        elif sort == "accessible_line_count":
            rows.sort(key=lambda row: row.accessible_line_count, reverse=(direction == "desc"))
            sort_key = "accessible_line_count"
        else:
            # Ordre par défaut = celui du lecteur miroir (plus récent d'abord).
            pass

        total = len(rows)
        clean_page, total_pages = _paginate(total, page, self._page_size)
        start = (clean_page - 1) * self._page_size
        page_rows = rows[start : start + self._page_size]
        return DeliveryNoteListResult(
            columns=columns,
            rows=page_rows,
            total=total,
            page=clean_page,
            total_pages=total_pages,
            sort=sort_key,
            direction=direction,
            search=search,
        )

    def delivery_note_detail(self, organization_id: int, serial: str) -> dict[str, Any] | None:
        """Détail d'un BL (lignes accessibles seules) — ``None`` générique.

        Le n° de BL, contrairement à une série produit, est PUBLIABLE en URL
        (spec Lot 4) — aucune résolution par identifiant opaque nécessaire pour
        LE BON lui-même. En revanche, chaque LIGNE doit lier vers sa fiche
        produit par id opaque (jamais la série) : ``normalized_serial``
        (ajouté au lecteur Lot 3 pour ce lot, cf. docstring
        ``read_public_delivery_note_detail``) est résolu ici en
        ``portal_asset_id`` puis SUPPRIMÉ de chaque ligne — il ne doit jamais
        atteindre le gabarit. Une ligne dont le produit n'a plus de droit actif
        (cas théorique : robustesse) obtient ``product_portal_asset_id: None``
        (le gabarit n'affiche alors pas de lien).
        """
        accessible = self._accessible_product_serials(organization_id)
        clean_serial = str(serial or "").strip()
        if not accessible or not clean_serial:
            return None
        detail = self._read_delivery_note_detail(clean_serial, set(accessible))
        if detail is None:
            return None
        clean_lines = []
        for line in detail.get("lines") or []:
            clean_line = dict(line)
            normalized_serial = str(clean_line.pop("normalized_serial", "") or "")
            clean_line["product_portal_asset_id"] = accessible.get(normalized_serial)
            clean_lines.append(clean_line)

        accessible_bundles = self._accessible_bundle_serials(organization_id)
        clean_bundles = []
        for bundle in detail.get("bundles") or []:
            clean_bundle = dict(bundle)
            bundle_key = normalize_serial(str(clean_bundle.get("serial") or ""))
            clean_bundle["portal_asset_id"] = accessible_bundles.get(bundle_key)
            clean_bundles.append(clean_bundle)

        detail = dict(detail)
        detail["lines"] = clean_lines
        detail["bundles"] = clean_bundles
        return detail
