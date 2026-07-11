"""Lecture publique minimale de la base miroir.

Ce module ne lit que la table publique synchronisee. Il ne depend pas de la
base intranet principale et ne doit jamais exposer d'historique, d'utilisateur,
de session ou de configuration interne.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any
from urllib.parse import quote

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.domain.public_assets import PublicAssetManager


@lru_cache(maxsize=1)
def mirror_public_engine():
    settings = get_settings()
    if not settings.mirror_database_url:
        return None
    return create_engine(
        settings.mirror_database_url,
        pool_pre_ping=True,
        pool_size=2,
        max_overflow=2,
        pool_recycle=settings.db_pool_recycle_seconds,
        pool_timeout=settings.db_pool_timeout_seconds,
        connect_args={"connect_timeout": settings.db_connect_timeout_seconds},
    )


def _map_public_product_row(row: Any, serial_fallback: str = "") -> dict[str, Any]:
    """Normalise une ligne miroir en fiche publique (valeurs + payload).

    Logique partagée par la résolution par numéro de série (héritée) et par
    **jeton opaque** (LOT 4) : reconstitue le dictionnaire de valeurs depuis le
    ``payload_json`` puis complète les champs structurés attendus par le template.
    """
    try:
        payload = json.loads(str(row.get("payload_json") or "[]"))
    except json.JSONDecodeError:
        payload = []
    if not isinstance(payload, list):
        payload = []
    clean_payload = [item for item in payload if isinstance(item, dict)]
    values = {
        str(item.get("key") or ""): str(item.get("value") or "")
        for item in clean_payload
        if item.get("key")
    }
    # Entrées « méta » (clé préfixée « _ », ex. _sav_email) : disponibles dans
    # ``values`` pour le routage interne mais JAMAIS affichées comme champ public.
    visible_payload = [
        item for item in clean_payload
        if not str(item.get("key") or "").startswith("_")
    ]
    values.setdefault("serial", str(row.get("serial") or serial_fallback))
    values.setdefault("product_family", str(row.get("product_family") or ""))
    values.setdefault("sous_ensemble", str(row.get("sous_ensemble") or ""))
    values.setdefault("date_fab", str(row.get("date_fab") or ""))
    values.setdefault("quality_updated_at", str(row.get("quality_updated_at") or ""))
    # #6 plaque signalétique : bloc méta (_nameplate) décodé en dict structuré
    # (identité fabricant + specs de la référence). None si plaque désactivée.
    nameplate: dict[str, Any] | None = None
    raw_nameplate = values.get("_nameplate")
    if raw_nameplate:
        try:
            parsed = json.loads(raw_nameplate)
            if isinstance(parsed, dict):
                nameplate = parsed
        except (json.JSONDecodeError, TypeError):
            nameplate = None
    return {
        "serial": row.get("serial") or serial_fallback,
        "product_family_id": int(row.get("product_family_id") or 0),
        "values": values,
        "payload": visible_payload,
        "nameplate": nameplate,
        "synced_at": row.get("synced_at"),
    }


def read_public_product_by_token(public_token: str) -> dict[str, Any] | None:
    """Retourne la fiche publique par **jeton opaque** (LOT 4) ou None.

    Chemin de résolution public principal : le QR encode ``/p/{public_token}`` et
    cette fonction retrouve la fiche sans jamais exposer ni accepter le numéro de
    série comme clé (anti-énumération).
    """
    engine = mirror_public_engine()
    if not public_token or engine is None:
        return None
    try:
        with engine.connect() as connection:
            row = connection.execute(
                text(
                    """
                    SELECT serial, product_family_id, product_family, sous_ensemble,
                           date_fab, quality_updated_at, payload_json,
                           visible_fields_json, synced_at
                    FROM mirror_public_product_sheets
                    WHERE public_token = :token
                    LIMIT 1
                    """
                ),
                {"token": public_token},
            ).mappings().first()
    except SQLAlchemyError:
        return None
    if row is None:
        return None
    return _map_public_product_row(row)


def read_public_product(serial: str) -> dict[str, Any] | None:
    """Retourne la fiche publique miroir par numéro de série ou None.

    Conservée pour l'usage interne et les tests ; le chemin PUBLIC officiel passe
    désormais par ``read_public_product_by_token`` (cf. app/public_main.py, qui
    n'expose plus la résolution par série).
    """
    engine = mirror_public_engine()
    if not serial or engine is None:
        return None
    try:
        with engine.connect() as connection:
            try:
                row = connection.execute(
                    text(
                        """
                        SELECT serial, product_family_id, product_family, sous_ensemble,
                               date_fab, quality_updated_at, payload_json,
                               visible_fields_json, synced_at
                        FROM mirror_public_product_sheets
                        WHERE serial = :serial
                        LIMIT 1
                        """
                    ),
                    {"serial": serial},
                ).mappings().first()
            except SQLAlchemyError:
                try:
                    connection.rollback()
                except SQLAlchemyError:
                    pass
                row = connection.execute(
                    text(
                        """
                        SELECT serial, product_family, sous_ensemble, date_fab,
                               quality_updated_at, payload_json, visible_fields_json, synced_at
                        FROM mirror_public_product_sheets
                        WHERE serial = :serial
                        LIMIT 1
                        """
                    ),
                    {"serial": serial},
                ).mappings().first()
    except SQLAlchemyError:
        return None
    if row is None:
        return None
    return _map_public_product_row(row, serial)


def _map_public_bundle_row(row: Any, serial_fallback: str = "") -> dict[str, Any]:
    """Normalise une ligne miroir bundle (items, familles, champs visibles).

    Logique partagée par la résolution par numéro (héritée) et par **jeton
    opaque** (LOT 4b).
    """
    try:
        payload = json.loads(str(row.get("payload_json") or "{}"))
    except json.JSONDecodeError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    raw_items = [item for item in payload.get("items", []) if isinstance(item, dict)]
    items: list[dict[str, Any]] = []
    for item in raw_items:
        clean = dict(item)
        product_serial = str(clean.get("product_serial") or clean.get("serial") or "")
        clean["product_serial"] = product_serial
        clean.setdefault("serial", product_serial)
        items.append(clean)
    family_ids = [int(value) for value in payload.get("family_ids", []) if str(value).isdigit()]
    raw_visible_fields = payload.get("visible_fields", [])
    visible_fields = [field for field in raw_visible_fields if isinstance(field, dict)]
    if not visible_fields:
        visible_fields = [
            {"key": "product_serial", "label": "Numero de serie"},
            {"key": "product_family", "label": "Produit"},
            {"key": "sous_ensemble", "label": "Sous-ensemble"},
            {"key": "date_fab", "label": "Date fabrication"},
        ]
    return {
        "serial": row.get("serial") or serial_fallback,
        "label": row.get("label") or payload.get("label") or "",
        "items": items,
        "family_ids": family_ids,
        "visible_fields": visible_fields,
        "synced_at": row.get("synced_at"),
    }


def read_public_bundle_by_token(public_token: str) -> dict[str, Any] | None:
    """Retourne le bundle public par **jeton opaque** (LOT 4b) ou None.

    Chemin de résolution public principal des bundles : le QR encode
    ``/b/{public_token}`` et cette fonction retrouve le bundle sans accepter le
    numéro BDL comme clé (anti-énumération).
    """
    engine = mirror_public_engine()
    if not public_token or engine is None:
        return None
    try:
        with engine.connect() as connection:
            row = connection.execute(
                text(
                    """
                    SELECT serial, label, payload_json, synced_at
                    FROM mirror_public_bundles
                    WHERE public_token = :token
                    LIMIT 1
                    """
                ),
                {"token": public_token},
            ).mappings().first()
    except SQLAlchemyError:
        return None
    if row is None:
        return None
    return _map_public_bundle_row(row)


def read_public_bundle(serial: str) -> dict[str, Any] | None:
    """Retourne le bundle public miroir par numéro (portail client) ou None.

    RESTAURÉE au Lot 4 du portail client : supprimée comme « code mort » par la
    PR #40 (plus d'appelant depuis le cutover QR), elle redevient le lecteur de
    la fiche bundle du portail (`/client/assets/{portal_asset_id}`) — la
    résolution se fait par série INTERNE après contrôle d'accès, jamais exposée
    en URL. Le chemin QR public officiel reste ``read_public_bundle_by_token``.
    """
    engine = mirror_public_engine()
    if not serial or engine is None:
        return None
    try:
        with engine.connect() as connection:
            row = connection.execute(
                text(
                    """
                    SELECT serial, label, payload_json, synced_at
                    FROM mirror_public_bundles
                    WHERE serial = :serial
                    LIMIT 1
                    """
                ),
                {"serial": serial},
            ).mappings().first()
    except SQLAlchemyError:
        return None
    if row is None:
        return None
    return _map_public_bundle_row(row, serial)


def _render_public_template(template: str, values: dict[str, str]) -> str:
    clean_template = str(template or "")
    try:
        return clean_template.format_map({key: str(value or "") for key, value in values.items()})
    except (KeyError, ValueError):
        return clean_template


def _sav_mailto_url(base_url: str, row: dict[str, Any], product: dict[str, Any] | None) -> str:
    if not base_url.lower().startswith("mailto:"):
        return ""
    values = dict((product or {}).get("values") or {})
    serial = str(values.get("serial") or (product or {}).get("serial") or "")
    product_family = str(values.get("product_family") or "")
    sous_ensemble = str(values.get("sous_ensemble") or "")
    template_values = {
        "serial": serial,
        "product": product_family,
        "product_family": product_family,
        "sous_ensemble": sous_ensemble,
        "date_fab": str(values.get("date_fab") or ""),
        "quality_updated_at": str(values.get("quality_updated_at") or ""),
    }
    subject = _render_public_template(
        str(row.get("mail_subject_template") or PublicAssetManager.DEFAULT_SAV_MAIL_SUBJECT),
        template_values,
    )
    header = _render_public_template(
        str(row.get("mail_body_header_template") or PublicAssetManager.DEFAULT_SAV_MAIL_HEADER),
        template_values,
    )
    lines = [
        header.strip(),
        "",
        f"Numero de serie : {serial or '-'}",
        f"Produit : {product_family or '-'}",
        f"Sous-ensemble : {sous_ensemble or '-'}",
        f"Date fabrication : {template_values['date_fab'] or '-'}",
        f"Date controle qualite : {template_values['quality_updated_at'] or '-'}",
    ]
    separator = "&" if "?" in base_url else "?"
    return (
        f"{base_url}{separator}"
        f"subject={quote(subject)}&body={quote(chr(10).join(lines))}"
    )


_SAV_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def _client_sav_base(product: dict[str, Any] | None) -> tuple[str, str]:
    """(base mailto, titre) du contact SAV du client, sinon ('', '').

    Lu depuis les entrées « méta » du payload (``_sav_email`` / ``_sav_title``),
    posées à la synchro d'après la fiche client. Le nom du client n'est jamais
    exposé publiquement, seul l'email de destination l'est.
    """
    values = dict((product or {}).get("values") or {})
    email = str(values.get("_sav_email") or "").strip()
    if not email or not _SAV_EMAIL_RE.fullmatch(email):
        return "", ""
    return f"mailto:{email}", str(values.get("_sav_title") or "").strip()


def read_public_assets(
    product_family_id: int | None = None,
    product: dict[str, Any] | None = None,
) -> dict[str, dict[str, Any]]:
    """Retourne uniquement les assets publics actifs."""

    engine = mirror_public_engine()
    if engine is None:
        return {}
    family_id = max(0, int(product_family_id or 0))
    # Distributeur SAV du client (v2.60.0) : surcharge la destination du bouton
    # SAV, ou le synthétise si la famille n'a pas d'asset SAV configuré.
    client_base, client_title = _client_sav_base(product)
    try:
        with engine.connect() as connection:
            try:
                rows = connection.execute(
                    text(
                        """
                        SELECT product_family_id, asset_key, enabled, title, filename,
                               content_type, OCTET_LENGTH(content) AS content_size,
                               external_url, mail_subject_template,
                               mail_body_header_template, updated_at
                        FROM mirror_public_family_assets
                        WHERE enabled = 1
                          AND product_family_id IN (0, :product_family_id)
                        ORDER BY product_family_id ASC
                        """
                    ),
                    {"product_family_id": family_id},
                ).mappings().all()
            except SQLAlchemyError:
                try:
                    connection.rollback()
                except SQLAlchemyError:
                    pass
                rows = connection.execute(
                    text(
                        """
                        SELECT product_family_id, asset_key, enabled, title, filename,
                               content_type, OCTET_LENGTH(content) AS content_size,
                               external_url,
                               NULL AS mail_subject_template,
                               NULL AS mail_body_header_template,
                               updated_at
                        FROM mirror_public_family_assets
                        WHERE enabled = 1
                          AND product_family_id IN (0, :product_family_id)
                        ORDER BY product_family_id ASC
                        """
                    ),
                    {"product_family_id": family_id},
                ).mappings().all()
    except SQLAlchemyError:
        return {}
    assets: dict[str, dict[str, Any]] = {}
    allowed = PublicAssetManager.PUBLIC_ASSETS
    for row in rows:
        key = str(row.get("asset_key") or "")
        if key not in allowed:
            continue
        kind = str(allowed[key]["kind"])
        has_file = int(row.get("content_size") or 0) > 0
        if kind != "link" and not has_file:
            continue
        external_url = str(row.get("external_url") or "")
        public_url = (
            f"/public-assets/{int(row.get('product_family_id') or 0)}/{key}"
            if has_file
            else external_url
        )
        if key == "sav_contact":
            base = client_base or external_url
            public_url = _sav_mailto_url(base, dict(row), product)
            if not public_url:
                continue
        asset_title = row.get("title") or allowed[key]["default_title"]
        if key == "sav_contact" and client_base and client_title:
            asset_title = client_title
        assets[key] = {
            "product_family_id": int(row.get("product_family_id") or 0),
            "asset_key": key,
            "kind": kind,
            "title": asset_title,
            "filename": row.get("filename") or "",
            "content_type": row.get("content_type") or "",
            "has_file": has_file,
            "url": public_url,
            "external_url": external_url,
            "mail_subject_template": row.get("mail_subject_template") or "",
            "mail_body_header_template": row.get("mail_body_header_template") or "",
            "updated_at": row.get("updated_at"),
        }
    # Aucun bouton SAV configuré pour la famille mais le produit a un distributeur :
    # on synthétise le bouton (mailto pré-rempli) vers ce distributeur.
    if "sav_contact" not in assets and client_base:
        synth_url = _sav_mailto_url(client_base, {}, product)
        if synth_url:
            cfg = allowed["sav_contact"]
            assets["sav_contact"] = {
                "product_family_id": family_id,
                "asset_key": "sav_contact",
                "kind": cfg["kind"],
                "title": client_title or cfg["default_title"],
                "filename": "",
                "content_type": "",
                "has_file": False,
                "url": synth_url,
                "external_url": client_base,
                "mail_subject_template": "",
                "mail_body_header_template": "",
                "updated_at": None,
            }
    return assets


def read_public_asset_content(product_family_id: int, asset_key: str) -> dict[str, Any] | None:
    """Lit le contenu binaire d'un asset public actif."""

    if asset_key not in PublicAssetManager.PUBLIC_ASSETS:
        return None
    clean_family_id = max(0, int(product_family_id or 0))
    engine = mirror_public_engine()
    if engine is None:
        return None
    try:
        with engine.connect() as connection:
            row = connection.execute(
                text(
                    """
                    SELECT product_family_id, asset_key, enabled, title, filename,
                           content_type, content
                    FROM mirror_public_family_assets
                    WHERE product_family_id = :product_family_id
                      AND asset_key = :asset_key
                      AND enabled = 1
                    LIMIT 1
                    """
                ),
                {"product_family_id": clean_family_id, "asset_key": asset_key},
            ).mappings().first()
    except SQLAlchemyError:
        return None
    if row is None or not row.get("content"):
        return None
    return {
        "asset_key": row.get("asset_key"),
        "title": row.get("title") or asset_key,
        "filename": row.get("filename") or f"{asset_key}.bin",
        "content_type": row.get("content_type") or "application/octet-stream",
        "content": row.get("content"),
    }
