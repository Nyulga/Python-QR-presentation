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
from app.domain.services.public_token import is_valid_public_token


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
    # Descripteurs de colonnes de la liste blanche produits (Lot 4, même patron
    # que les ``line_columns`` des bons de livraison) : ordre + libellés des
    # champs choisis en réglage — le "serial" y figure toujours (forcé côté
    # synchro par ``clean_public_fields``). Absent d'une ligne miroir antérieure
    # au Lot 4 (colonne non encore synchronisée) : liste vide, défensif.
    try:
        raw_visible_fields = json.loads(str(row.get("visible_fields_json") or "[]"))
    except (json.JSONDecodeError, TypeError):
        raw_visible_fields = []
    if not isinstance(raw_visible_fields, list):
        raw_visible_fields = []
    visible_fields = [item for item in raw_visible_fields if isinstance(item, dict)]
    return {
        "serial": row.get("serial") or serial_fallback,
        "product_family_id": int(row.get("product_family_id") or 0),
        "values": values,
        "payload": visible_payload,
        "visible_fields": visible_fields,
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


def read_public_token_by_serial(normalized_serial: str) -> str | None:
    """Retourne le **jeton opaque** d'une fiche produit publiée, par n° de série.

    Chemin STRICTEMENT interne à la recherche publique série+code (lot R1) :
    appelé UNIQUEMENT après vérification HMAC réussie du code de vérification
    (``app.public_main`` — jamais avant, pour ne pas créer d'oracle de timing
    base-de-données sur l'existence d'une série). Ne renvoie QUE le jeton, jamais
    la fiche : l'appelant redirige vers ``/p/{token}`` (le rendu public normal,
    chemin anti-énumération inchangé). ``None`` si la série n'existe pas au miroir
    ou n'a pas (encore) de jeton — indistinguable côté appelant d'un code faux.
    Requête paramétrée par série NORMALISÉE (comme stockée au miroir).
    """
    engine = mirror_public_engine()
    serial = str(normalized_serial or "").strip()
    if not serial or engine is None:
        return None
    try:
        with engine.connect() as connection:
            row = connection.execute(
                text(
                    """
                    SELECT public_token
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
    token = str(row.get("public_token") or "").strip()
    return token or None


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
    if not visible_fields and "visible_fields" not in payload:
        # Payload d'HÉRITAGE (antérieur à la clé) : colonnes historiques par
        # défaut. Depuis le lot P3 la clé est TOUJOURS écrite par la synchro —
        # une liste VIDE est un état légitime (aucune référence du bundle ne
        # publie de champ) et ne doit PAS réinjecter de colonnes.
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


def _map_public_rma_row(row: Any) -> dict[str, Any]:
    """Normalise une ligne miroir de dossier SAV (lot S5).

    Le ``payload_json`` a déjà été EXPURGÉ à la projection : ce mappeur ne fait
    que le décoder défensivement. Il n'ajoute AUCUN champ et n'en devine aucun —
    tout ce qui n'est pas dans la ligne miroir n'existe pas pour le public.
    """
    try:
        payload = json.loads(str(row.get("payload_json") or "{}"))
    except json.JSONDecodeError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    return {
        "rma_number": str(row.get("rma_number") or ""),
        # Libellé FRANÇAIS du statut, posé à la projection (jamais la clé
        # technique : la page publique ne parle pas le vocabulaire interne).
        "status": str(row.get("status") or ""),
        "opened_at": row.get("opened_at"),
        # Champs optionnels cochés : liste ordonnée de {key, label, value}.
        "fields": [item for item in payload.get("fields", []) if isinstance(item, dict)],
        "items": [item for item in payload.get("items", []) if isinstance(item, dict)],
        "synced_at": row.get("synced_at"),
    }


def read_public_rma_by_token(public_token: str) -> dict[str, Any] | None:
    """Retourne le dossier SAV public par **jeton opaque** (lot S5) ou ``None``.

    Le QR de l'étiquette SAV (S4) encode ``/r/{public_token}`` : ce jeton est la
    SEULE clé de lecture. Le numéro ``RMA-AAAA-XXXXXX`` n'est jamais accepté en
    entrée (anti-énumération, invariant §4.7).

    GARDE D'ENTRÉE — ``is_valid_public_token`` AVANT toute requête : un jeton
    ``None`` ou ``""`` est rejeté ici, jamais transmis à SQL. C'est le pendant,
    côté miroir, du piège fermé dans ``RmaRepository.find_by_public_token`` :
    une comparaison SQLAlchemy avec ``None`` ne compare pas, elle teste la
    nullité — et une colonne ``public_token`` nulle, c'est exactement un dossier
    RÉVOQUÉ. Ici le miroir ne contient jamais de jeton nul (la projection ne les
    insère pas), mais la garde reste : elle rend le contrat vrai des deux côtés
    de la cloison.

    Un dossier absent du miroir (jamais synchronisé, jeton révoqué, ou
    interrupteur éteint) est indistinguable d'un jeton inexistant : ``None``.
    """
    # Garde AVANT le moteur : un jeton invalide ne doit provoquer NI requête, NI
    # ouverture de connexion (ordre volontairement différent des lecteurs
    # produits/bundles, où le moteur est résolu en premier).
    if not is_valid_public_token(public_token):
        return None
    engine = mirror_public_engine()
    if engine is None:
        return None
    try:
        with engine.connect() as connection:
            row = connection.execute(
                text(
                    """
                    SELECT rma_number, status, opened_at, payload_json, synced_at
                    FROM mirror_public_rma_cases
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
    return _map_public_rma_row(row)


def read_public_rma_comments(public_token: str) -> list[dict[str, Any]]:
    """Messages du SAV visibles par le client, du plus ancien au plus récent.

    Même garde d'entrée que ``read_public_rma_by_token``. La table miroir ne
    contient QUE des commentaires à visibilité ``customer`` dont la case est
    cochée (filtrage à la PROJECTION) et leur auteur y est déjà réduit à un
    libellé neutre : cette lecture n'a rien à filtrer, et ne doit surtout pas
    donner l'illusion qu'elle protège quoi que ce soit.
    """
    if not is_valid_public_token(public_token):
        return []
    engine = mirror_public_engine()
    if engine is None:
        return []
    try:
        with engine.connect() as connection:
            rows = connection.execute(
                text(
                    """
                    SELECT created_at, author_label, content
                    FROM mirror_public_rma_comments
                    WHERE public_token = :token
                    ORDER BY id
                    """
                ),
                {"token": public_token},
            ).mappings().all()
    except SQLAlchemyError:
        return []
    return [
        {
            "created_at": row.get("created_at"),
            "author_label": str(row.get("author_label") or ""),
            "content": str(row.get("content") or ""),
        }
        for row in rows
    ]


def _parse_delivery_note_header(row: Any) -> dict[str, Any]:
    """Décode le payload d'en-tête d'un bon de livraison miroir (Lot 3)."""
    try:
        payload = json.loads(str(row.get("payload_json") or "{}"))
    except json.JSONDecodeError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    header_fields = [f for f in payload.get("header_fields", []) if isinstance(f, dict)]
    line_columns = [c for c in payload.get("line_columns", []) if isinstance(c, dict)]
    bundles = [b for b in payload.get("bundles", []) if isinstance(b, dict)]
    return {
        "serial": str(row.get("serial") or ""),
        "header_fields": header_fields,
        "line_columns": line_columns,
        "bundles": bundles,
        "synced_at": row.get("synced_at"),
    }


def _serial_in_bindings(normalized_serials: set[str]) -> tuple[str, dict[str, str]]:
    """Construit le fragment ``IN (:s0, :s1, ...)`` + les paramètres liés.

    Paramètres SQLAlchemy liés (jamais d'interpolation de valeur) : les séries
    accessibles proviennent de ``portal_asset_access`` (côté appelant portail).
    Partagé par les lecteurs multi-tenant produits (Lot 4) et bons de
    livraison (Lot 3).
    """
    params = {f"s{i}": serial for i, serial in enumerate(sorted(normalized_serials))}
    placeholders = ", ".join(f":{name}" for name in params)
    return placeholders, params


def read_public_products_for_serials(normalized_serials: set[str]) -> list[dict[str, Any]]:
    """Fiches produit miroir accessibles pour un ensemble de séries (Lot 4).

    Multi-tenant DÉRIVÉ à la lecture, même patron que
    ``read_public_delivery_notes_for_serials`` : les séries proviennent de
    ``portal_asset_access.list_for_organization`` (droits ACTIFS de type
    ``product`` de l'entreprise) — aucune série n'est devinée ici. Ensemble
    vide → liste vide (refus par défaut, anti-énumération). Colonnes déjà
    limitées à la liste blanche publiée (``payload``/``values``, dérivées de
    ``visible_fields_json`` côté appelant) : ce lecteur ne fait QUE joindre la
    fiche déjà expurgée à la synchro, jamais de colonne hors liste blanche.
    """
    engine = mirror_public_engine()
    if engine is None or not normalized_serials:
        return []
    placeholders, params = _serial_in_bindings(normalized_serials)
    try:
        with engine.connect() as connection:
            rows = connection.execute(
                text(
                    f"""
                    SELECT serial, product_family_id, product_family, sous_ensemble,
                           date_fab, quality_updated_at, payload_json,
                           visible_fields_json, synced_at
                    FROM mirror_public_product_sheets
                    WHERE serial IN ({placeholders})
                    """  # nosec B608 — placeholders = ":sN" (paramètres SQLAlchemy liés)
                ),
                params,
            ).mappings().all()
    except SQLAlchemyError:
        return []
    return [_map_public_product_row(row) for row in rows]


def read_public_delivery_notes_for_serials(
    normalized_serials: set[str],
) -> list[dict[str, Any]]:
    """Bons de livraison miroir visibles pour un ensemble de séries accessibles.

    Multi-tenant DÉRIVÉ à la lecture (Lot 3) : un bon est visible si ≥1 de ses
    lignes porte une série NORMALISÉE présente dans ``normalized_serials`` (les
    séries de l'entreprise via ``portal_asset_access``). Aucune série n'est
    exposée — la jointure se fait sur la clé normalisée interne. Ensemble vide →
    liste vide (refus par défaut, anti-énumération). Ordre : plus récent d'abord.
    """
    engine = mirror_public_engine()
    if engine is None or not normalized_serials:
        return []
    placeholders, params = _serial_in_bindings(normalized_serials)
    try:
        with engine.connect() as connection:
            rows = connection.execute(
                text(
                    f"""
                    SELECT n.id, n.serial, n.payload_json, n.synced_at,
                           COUNT(*) AS accessible_line_count
                    FROM mirror_public_delivery_notes n
                    JOIN mirror_public_delivery_note_lines l
                      ON l.delivery_note_id = n.id
                    WHERE l.normalized_serial IN ({placeholders})
                    GROUP BY n.id
                    ORDER BY n.id DESC
                    """  # nosec B608 — placeholders = ":sN" (paramètres SQLAlchemy liés)
                ),
                params,
            ).mappings().all()
    except SQLAlchemyError:
        return []
    result: list[dict[str, Any]] = []
    for row in rows:
        header = _parse_delivery_note_header(row)
        header["accessible_line_count"] = int(row.get("accessible_line_count") or 0)
        result.append(header)
    return result


def read_public_delivery_note_detail(
    serial: str, normalized_serials: set[str]
) -> dict[str, Any] | None:
    """Détail d'un bon de livraison miroir, restreint aux lignes accessibles.

    Anti-énumération : renvoie ``None`` si le bon n'existe pas OU si aucune de ses
    lignes n'est accessible à l'entreprise (réponse générique, indistinguable
    d'un bon inexistant). Ne renvoie QUE les lignes dont la série normalisée est
    accessible, et QUE les bundles dont ≥1 produit accessible figure dans le bon.

    Extension Lot 4 (écart signalé — pas de modification du filtrage Lot 3) :
    chaque ligne porte désormais ``normalized_serial`` — nécessaire au Lot 4
    pour lier une ligne à sa fiche produit (id opaque), la liste blanche BL ne
    publiant pas forcément un champ suffisant pour cela. Clé strictement
    INTERNE : ``PortalCatalogService.delivery_note_detail`` la résout en
    ``portal_asset_id`` puis la retire avant tout passage au gabarit — elle ne
    doit JAMAIS atteindre le HTML rendu.
    """
    engine = mirror_public_engine()
    clean_serial = str(serial or "").strip()
    if engine is None or not clean_serial or not normalized_serials:
        return None
    placeholders, params = _serial_in_bindings(normalized_serials)
    try:
        with engine.connect() as connection:
            header_row = connection.execute(
                text(
                    """
                    SELECT id, serial, payload_json, synced_at
                    FROM mirror_public_delivery_notes
                    WHERE serial = :serial
                    LIMIT 1
                    """
                ),
                {"serial": clean_serial},
            ).mappings().first()
            if header_row is None:
                return None
            line_params = {**params, "note_id": int(header_row["id"])}
            line_rows = connection.execute(
                text(
                    f"""
                    SELECT normalized_serial, bundle_serial, payload_json
                    FROM mirror_public_delivery_note_lines
                    WHERE delivery_note_id = :note_id
                      AND normalized_serial IN ({placeholders})
                    ORDER BY id
                    """  # nosec B608 — placeholders = ":sN" (paramètres SQLAlchemy liés)
                ),
                line_params,
            ).mappings().all()
    except SQLAlchemyError:
        return None
    if not line_rows:
        # Bon existant mais aucune ligne accessible → réponse générique (None).
        return None
    header = _parse_delivery_note_header(header_row)
    lines: list[dict[str, Any]] = []
    accessible_bundle_serials: set[str] = set()
    for row in line_rows:
        try:
            line_payload = json.loads(str(row.get("payload_json") or "{}"))
        except json.JSONDecodeError:
            line_payload = {}
        values = line_payload.get("values") if isinstance(line_payload, dict) else {}
        bundle_serial = str(row.get("bundle_serial") or "")
        if bundle_serial:
            accessible_bundle_serials.add(bundle_serial)
        lines.append(
            {
                "values": values if isinstance(values, dict) else {},
                "bundle_serial": bundle_serial,
                # Clé INTERNE, jamais destinée au rendu (le Lot 4 la résout en
                # ``portal_asset_id`` opaque puis la retire avant tout gabarit —
                # cf. ``PortalCatalogService.delivery_note_detail``). Nécessaire
                # pour lier chaque ligne à sa fiche produit sans deviner la
                # série depuis les valeurs publiées (souvent absente d'entre
                # elles selon la liste blanche choisie).
                "normalized_serial": str(row.get("normalized_serial") or ""),
            }
        )
    header["lines"] = lines
    # Bundles filtrés : uniquement ceux ayant ≥1 produit accessible dans ce bon.
    header["bundles"] = [
        bundle
        for bundle in header["bundles"]
        if str(bundle.get("serial") or "") in accessible_bundle_serials
    ]
    return header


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
