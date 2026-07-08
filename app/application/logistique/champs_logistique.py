"""Champs logistique : application des valeurs saisies, validation, enregistrement.

Couche : application. Module métier : logistique.
Regroupe toute la logique d'application des champs de l'étape « logistique »
(champs système fixes + champs personnalisés globaux/spécifiques) : lecture des
valeurs soumises, écriture en base, contrôle des champs obligatoires, et la
transaction associée. Extrait des routes web (SKILL §10 : la transaction ne vit
pas dans un contrôleur).

Entrée : ces fonctions reçoivent le formulaire soumis (``form``, mapping en
lecture seule façon ``FormData`` : ``.get`` / ``.getlist``). C'est un compromis
pragmatique assumé — pré-extraire en amont les dizaines de clés dynamiques
(``logistique_custom_field_<id>_<serial>`` …) ne ferait que déplacer le même
couplage avec plus de code. Aucune écriture HTTP / template ici.

Effets de bord : écritures BD (champs système/personnalisés, journal), ``flush``,
``commit`` / ``rollback`` selon la fonction (documenté sur chacune).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.domain.models import User
from app.domain.repositories import (
    AppSettingRepository,
    ClientRepository,
    ProductFieldRepository,
    ProductLogger,
    ProductRepository,
)

# Libellés de champs personnalisés qui doublent un champ système (exclus du volet).
_LOGISTIQUE_SYSTEM_LABELS = frozenset({
    "serial", "numero", "numeroserie", "produit", "soussemble", "sousensemble",
    "ordrefabrication", "client", "statut", "emplacement", "fiche",
})


def _norm_label(s: str) -> str:
    return "".join(c for c in str(s or "").lower() if c.isalnum())


def _field_value(form, field: dict[str, object], base_name: str) -> str:  # type: ignore[no-untyped-def]
    if field.get("field_type") == "select" and field.get("options"):
        selected = str(form.get(f"{base_name}_select", "")).strip()
        if selected == "__manual__":
            selected = str(form.get(f"{base_name}_manual", "")).strip()
        return selected
    return str(form.get(base_name, "")).strip()


def _resolve_system_value(form, field, base):  # type: ignore[no-untyped-def]
    """Valeur d'un champ fixe logistique : menu deroulant ou saisie libre.

    Le champ « client » est TOUJOURS un menu deroulant strict (registre Fiche
    Client), meme sans option — on lit donc son ``_select`` sans saisie libre.
    """
    if field.get("options") or field.get("key") == "client":
        selected = str(form.get(f"{base}_select", "")).strip()
        if selected == "__manual__":
            selected = str(form.get(f"{base}_manual", "")).strip()
        return selected
    return str(form.get(base, "")).strip()


def logistique_system_fields(db: Session) -> list[dict[str, Any]]:
    """Champs fixes (client, emplacement...) regles sur l'etape "logistique".

    Le champ « client » est un menu deroulant STRICT alimente par le registre
    Fiche Client ; les autres proposent leurs options reglees + saisie libre.
    """
    settings_repo = AppSettingRepository(db)
    options = settings_repo.product_system_field_options()
    stages = settings_repo.product_system_field_stages()
    labels = settings_repo.product_field_labels()
    client_names = ClientRepository(db).names()
    fields: list[dict[str, Any]] = []
    for key in AppSettingRepository.SYSTEM_ATTRIBUTE_KEYS:
        if key != "client" and stages.get(key) != "logistique":
            continue
        field_options = list(client_names) if key == "client" else options.get(key, [])
        fields.append({"key": key, "label": labels.get(key, key), "options": field_options})
    return fields


def logistique_displayed_custom_fields(db: Session) -> list[dict[str, Any]]:
    """Champs personnalises de l'etape "logistique" reellement affiches dans le
    volet (on exclut les libelles qui doublent un champ systeme)."""
    return [
        f for f in ProductFieldRepository(db).active_fields("logistique")
        if _norm_label(f.get("label", "")) not in _LOGISTIQUE_SYSTEM_LABELS
    ]


def order_number_from_form(form) -> str:  # type: ignore[no-untyped-def]
    """Numero de commande saisi dans l'action logistique.

    `bundle_label` reste lu en compatibilite avec les anciens formulaires/API.
    """
    return str(form.get("order_number") or form.get("bundle_label") or "").strip()[:150]


def _apply_logistique_system_fields(form, serials, products, fields, user):  # type: ignore[no-untyped-def]
    """Affecte les champs fixes logistique : saisie par lot prioritaire, sinon
    valeur de la ligne. Les valeurs vides ne touchent pas l'existant."""
    for field_def in fields:
        key = field_def["key"]
        batch = _resolve_system_value(form, field_def, f"logistique_sysfield_{key}_batch")
        for serial in serials:
            row = _resolve_system_value(form, field_def, f"logistique_sysfield_{key}_{serial}")
            value = batch or row
            if value:
                products.set_system_field(serial, key, value, user)


def _save_logistique_custom_fields(form, serials, db, products, user) -> int:  # type: ignore[no-untyped-def]
    """Enregistre les valeurs des champs personnalises logistique (lot ou ligne).

    Extrait de l'ancien bouton "Enregistrer champs" : la sauvegarde est desormais
    fusionnee dans les actions Expedier / Creer un bundle (v2.4.0).
    """
    field_repo = ProductFieldRepository(db)
    global_fields = field_repo.active_fields("logistique")
    rows_by_serial = {row["serial"]: row for row in products.active_by_serials(serials)}
    logger = ProductLogger(db)
    saved = 0
    for serial in serials:
        product = rows_by_serial.get(serial)
        if not product:
            continue
        # Champs à enregistrer pour CE produit : globaux + SPÉCIFIQUES (sous-ensemble
        # + référence du produit). Les spécifiques saisis PAR LOT dans le rail (quand
        # la liste est filtrée par réf) sont ainsi persistés, pas seulement les
        # globaux (v2.55.0) — sinon un champ spécifique obligatoire resterait bloquant.
        fields = list(global_fields)
        sous_id = product.get("sous_ensemble_id")
        if sous_id:
            ref_id = int(product.get("reference_id") or 0) or None
            fields += field_repo.active_specific_fields(int(sous_id), "logistique", reference_id=ref_id)
        if not fields:
            continue
        values: dict[int, str] = {}
        for field_def in fields:
            field_id = int(field_def["id"])
            batch_value = _field_value(form, field_def, f"logistique_batch_custom_field_{field_id}")
            row_value = _field_value(form, field_def, f"logistique_custom_field_{field_id}_{serial}")
            values[field_id] = batch_value or row_value
        if values:
            old, new, changed = field_repo.save_values(int(product["id"]), values, user)
            if changed:
                logger.log(user, serial, "custom_fields_updated", old, new)
                saved += 1
    return saved


def _missing_all_logistique_fields(db, serials, products) -> dict[str, list[str]]:  # type: ignore[no-untyped-def]
    """Pour chaque serial : libelles des champs AFFICHES (systeme + personnalises)
    encore vides apres application. v2.4.0 : *tous* les champs du volet sont
    obligatoires (et plus seulement ceux marques "requis")."""
    sys_fields = logistique_system_fields(db)
    custom_fields = logistique_displayed_custom_fields(db)
    field_repo = ProductFieldRepository(db)
    rows = {row["serial"]: row for row in products.active_by_serials(serials)}
    result: dict[str, list[str]] = {}
    for serial in serials:
        row = rows.get(serial, {})
        missing: list[str] = []
        for field_def in sys_fields:
            if not str(row.get(field_def["key"]) or "").strip():
                missing.append(field_def["label"])
        existing: dict[int, str] | None = None
        if custom_fields and row.get("id"):
            existing = field_repo.values_for_product(int(row["id"]))
            for field_def in custom_fields:
                if not str(existing.get(int(field_def["id"])) or "").strip():
                    missing.append(field_def["label"])
        # v2.19.0 : champs spécifiques (logistique) du sous-ensemble du produit,
        # saisis sur la fiche → obligatoires avant expédition/bundle.
        # v2.33.0 : deux niveaux → communs du sous-ensemble + propres à la référence
        # du produit uniquement (jamais ceux des AUTRES références).
        sous_id = row.get("sous_ensemble_id")
        if sous_id and row.get("id"):
            if existing is None:
                existing = field_repo.values_for_product(int(row["id"]))
            ref_id = int(row.get("reference_id") or 0) or None
            for field_def in field_repo.active_specific_fields(
                int(sous_id), "logistique", reference_id=ref_id
            ):
                if not str(existing.get(int(field_def["id"])) or "").strip():
                    missing.append(field_def["label"])
        if missing:
            result[serial] = missing
    return result


@dataclass
class ValidationChamps:
    """Résultat de l'application + validation des champs logistique d'un lot.

    ``ok`` vrai si tous les champs affichés sont remplis (écritures conservées,
    en attente du commit du cas d'usage appelant). Sinon la transaction a été
    annulée (``rollback``) et ``missing_labels`` / ``missing_serials`` alimentent
    le message d'erreur construit par la route (présentation).
    """

    ok: bool
    missing_labels: list[str] = field(default_factory=list)
    missing_serials: list[str] = field(default_factory=list)


def appliquer_et_valider_champs_logistique(
    db: Session, form, user: User, serials: list[str]  # type: ignore[no-untyped-def]
) -> ValidationChamps:
    """Applique les champs (système + personnalisés) puis valide que TOUT est rempli.

    Tronc commun Expédier / Bon de livraison. En cas de champ manquant, ANNULE la
    transaction (``rollback``) pour ne rien persister ; sinon laisse les écritures
    en attente — le cas d'usage appelant (expédition, bon de livraison) portera le
    ``commit`` atomique final.

    Effets de bord : écritures BD (champs), ``flush`` ; ``rollback`` si champ manquant.
    """
    products = ProductRepository(db)
    _apply_logistique_system_fields(form, serials, products, logistique_system_fields(db), user)
    _save_logistique_custom_fields(form, serials, db, products, user)
    db.flush()
    missing = _missing_all_logistique_fields(db, serials, products)
    if missing:
        db.rollback()
        labels = sorted({label for labels in missing.values() for label in labels})
        return ValidationChamps(ok=False, missing_labels=labels, missing_serials=list(missing.keys()))
    return ValidationChamps(ok=True)


def enregistrer_champs_logistique(db: Session, form, user: User, serials: list[str]) -> int:  # type: ignore[no-untyped-def]
    """Cas d'usage « Enregistrer les champs logistiques » (route ``fields/save``).

    Applique les champs système, puis enregistre les champs personnalisés globaux
    saisis (lot ou ligne) pour chaque produit, journalise les changements et
    valide la transaction.

    Retour : nombre de fiches produit réellement modifiées.
    Effets de bord : écritures BD (champs + journal) + ``commit``.
    """
    products = ProductRepository(db)
    _apply_logistique_system_fields(form, serials, products, logistique_system_fields(db), user)
    field_repo = ProductFieldRepository(db)
    fields = field_repo.active_fields("logistique")
    rows_by_serial = {row["serial"]: row for row in products.active_by_serials(serials)}
    saved = 0
    logger = ProductLogger(db)
    for serial in serials:
        product = rows_by_serial.get(serial)
        if not product:
            continue
        values: dict[int, str] = {}
        for field_def in fields:
            field_id = int(field_def["id"])
            batch_value = _field_value(form, field_def, f"logistique_batch_custom_field_{field_id}")
            row_value = _field_value(form, field_def, f"logistique_custom_field_{field_id}_{serial}")
            values[field_id] = batch_value or row_value
        old, new, changed = field_repo.save_values(int(product["id"]), values, user) if values else ({}, {}, False)
        if changed:
            logger.log(user, serial, "custom_fields_updated", old, new)
            saved += 1
    db.commit()
    return saved
