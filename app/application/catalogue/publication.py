"""Cas d'usage : publication publique PAR RÉFÉRENCE COMMERCIALE — matrice + aperçu.

Couche : application. Module métier : catalogue — références commerciales
(mission v1.2.0 : la politique de publication suit la COMMERCIALE, plus
l'article — lot P4 d'origine déménagé avec la section). L'utilisateur configure
une RÈGLE MÉTIER sur la commerciale (« Publication publique » — §21 : « Visible
sur la fiche publique », « Visible dans les bundles », « Interne uniquement ») ;
jamais du SQL.

Trois responsabilités :
- ``publication_par_commerciale`` : construit CÔTÉ SERVEUR, pour chaque carte de
  la fenêtre /products/commercial-references, les lignes de la matrice (depuis
  les listes blanches de la sync miroir — jamais en dur dans le gabarit) et
  l'aperçu 2 panneaux. L'aperçu fiche passe par
  ``MirrorSyncService.sheet_publication_plan`` — LE même résolveur que la
  synchro (§20), jamais une copie ; il ne journalise pas (§18 — précédent
  posé au lot P2 : pures lectures, ``record_system_event`` réservé à la sync).
- ``enregistrer_publication_commerciale`` : POST par commerciale → remplacement
  atomique des DEUX surfaces (``replace_surface``), commit si tout passe,
  rollback complet sinon (une ``ValueError`` du repository = message propre,
  jamais un 500, politique STRICTEMENT inchangée).

Effets de bord : écritures BD (politique + journal produit) + commit/rollback.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.domain.mirror_sync import MirrorSyncService
from app.domain.repositories.commercial_reference_publication import (
    CommercialReferencePublicationRepository,
)
from app.domain.repositories.nameplate import PRODUCT_FIELD_LABELS
from app.domain.repositories.reference_publication import (
    SHEET_EXTRA_KEYS,
    SURFACE_BUNDLE,
    SURFACE_PRODUCT_SHEET,
)

# Libellés des pseudo-clés fiche absentes de ``PRODUCT_FIELD_LABELS``
# (terminologie §21 — jamais « champs synchronisés »).
_EXTRA_KEY_LABELS: dict[str, str] = {
    "sav_contact": "Contact SAV",
    "nameplate_specs": "Plaque signalétique — lignes Conformité",
}

# Même donnée, clés différentes entre les deux listes blanches de la sync :
# la matrice les présente sur UNE ligne (le n° de série du produit).
_SHEET_TO_BUNDLE: dict[str, str] = {"serial": "product_serial"}


def _pseudo_key_label(key: str) -> str:
    """Libellé d'une pseudo-clé fiche (identité référence via la plaque, sinon table locale)."""
    return PRODUCT_FIELD_LABELS.get(key) or _EXTRA_KEY_LABELS.get(key, key)


def _matrix_rows(
    policy_sheet: list[str],
    policy_bundle: list[str],
    custom_fields: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Lignes de la matrice « Publication publique » d'UNE référence.

    Construites depuis les listes blanches serveur (``PUBLIC_FIELDS``,
    ``PUBLIC_BUNDLE_FIELDS``, ``SHEET_EXTRA_KEYS``) + les champs personnalisés
    APPLICABLES à la référence — donc un champ ajouté à une liste blanche (ex.
    micro-lot P3b côté bundle) apparaît sans retoucher le gabarit. Une cellule :

    - ``key`` absente (None) → « N/A » (la donnée n'existe pas sur la surface) ;
    - ``locked`` → « 🔒 Toujours interne » (``sensitive`` : non cochable, jamais
      soumise — le serveur la refuse de toute façon, SEC-1) ;
    - ``required`` → toujours publiée (identité du produit : cochée, verrouillée,
      re-soumise en champ caché — ``sheet_publication_plan`` force ``serial``
      quoi qu'il arrive, l'UI dit la vérité) ;
    - sinon case cochable, état initial = politique de la référence.
    """
    sheet_meta = MirrorSyncService.PUBLIC_FIELDS
    bundle_meta = MirrorSyncService.PUBLIC_BUNDLE_FIELDS
    checked_sheet = set(policy_sheet)
    checked_bundle = set(policy_bundle)

    def _cell(key: str | None, meta: dict[str, Any] | None, checked_keys: set[str]) -> dict[str, Any] | None:
        if key is None or meta is None:
            return None
        return {
            "key": key,
            "locked": bool(meta.get("sensitive")),
            "required": bool(meta.get("required")),
            "checked": bool(meta.get("required")) or key in checked_keys,
        }

    rows: list[dict[str, Any]] = []
    # Suture P3b (merge 1.56.0) : les pseudo-clés fiche qui existent AUSSI côté
    # bundle depuis le micro-lot P3b (identité de la référence) s'apparient sur
    # UNE ligne « Référence »/« Désignation » — réservées ici pour que la boucle
    # des clés bundle-seules ne les rende pas une seconde fois.
    paired_bundle_keys: set[str] = {
        key for key in SHEET_EXTRA_KEYS if key in bundle_meta
    }
    for key, meta in sheet_meta.items():
        bundle_key = _SHEET_TO_BUNDLE.get(key, key)
        bundle_field = bundle_meta.get(bundle_key)
        if bundle_field is not None:
            paired_bundle_keys.add(bundle_key)
        rows.append(
            {
                "label": meta["label"],
                "sheet": _cell(key, meta, checked_sheet),
                "bundle": _cell(bundle_key if bundle_field else None, bundle_field, checked_bundle),
            }
        )
    for key, meta in bundle_meta.items():
        if key in paired_bundle_keys:
            continue
        rows.append(
            {
                "label": meta["label"],
                "sheet": None,
                "bundle": _cell(key, meta, checked_bundle),
            }
        )
    for key in SHEET_EXTRA_KEYS:
        # specs / SAV : pas de clé bundle → N/A ; identité référence : cochable
        # côté bundle depuis le micro-lot P3b (ligne appariée, cf. suture).
        bundle_field = bundle_meta.get(key)
        rows.append(
            {
                "label": _pseudo_key_label(key),
                "sheet": _cell(key, {}, checked_sheet),
                "bundle": _cell(key if bundle_field else None, bundle_field, checked_bundle),
            }
        )
    for field in custom_fields:
        key = f"custom:{int(field['id'])}"
        rows.append(
            {
                "label": field["label"],
                "is_custom": True,
                # Champ personnalisé applicable : cochable sur les DEUX surfaces (§12).
                "sheet": _cell(key, {}, checked_sheet),
                "bundle": _cell(key, {}, checked_bundle),
            }
        )
    return rows


def _preview_sheet(
    policy_sheet: list[str], custom_labels: dict[int, str]
) -> list[dict[str, str]]:
    """Panneau « Fiche publique » : ce que la référence publierait RÉELLEMENT.

    Résolu par ``sheet_publication_plan`` — le MÊME résolveur que la synchro
    (§20). Les ``custom_ids`` du plan sont recoupés avec les champs APPLICABLES
    (la revalidation d'applicabilité est à la charge de l'appelant, dixit le
    résolveur). Les pseudo-clés actives sont rendues avec leur libellé (identité
    de la référence, mention contact SAV, mention specs plaque).
    """
    plan = MirrorSyncService.sheet_publication_plan(policy_sheet)
    rows = [
        {"key": key, "label": MirrorSyncService.PUBLIC_FIELDS[key]["label"]}
        for key in plan["fields"]
    ]
    if plan["publish_reference_code"]:
        rows.append({"key": "reference_code", "label": _pseudo_key_label("reference_code")})
    if plan["publish_reference_designation"]:
        rows.append(
            {"key": "reference_designation", "label": _pseudo_key_label("reference_designation")}
        )
    rows.extend(
        {"key": f"custom:{field_id}", "label": custom_labels[field_id]}
        for field_id in plan["custom_ids"]
        if field_id in custom_labels
    )
    if plan["publish_sav_contact"]:
        rows.append({"key": "sav_contact", "label": _pseudo_key_label("sav_contact")})
    if "nameplate_specs" in plan["nameplate_allowed"]:
        rows.append({"key": "nameplate_specs", "label": _pseudo_key_label("nameplate_specs")})
    return rows


def _preview_bundle(
    policy_bundle: list[str], custom_labels: dict[int, str]
) -> list[dict[str, str]]:
    """Panneau « Bundle » : clés effectivement publiables, avec libellés.

    Même construction que ``visible_fields`` de la sync bundle (lot P3) pour UNE
    référence : ordre canonique de ``PUBLIC_BUNDLE_FIELDS`` ∩ politique
    (``sensitive`` exclu — défense en profondeur), puis les ``custom:<id>`` de
    la politique recoupés avec les champs APPLICABLES.
    """
    allowed = set(policy_bundle)
    rows = [
        {"key": key, "label": meta["label"]}
        for key, meta in MirrorSyncService.PUBLIC_BUNDLE_FIELDS.items()
        if key in allowed and not meta.get("sensitive")
    ]
    for key in policy_bundle:
        if not key.startswith("custom:"):
            continue
        try:
            field_id = int(key.split(":", 1)[1])
        except (TypeError, ValueError):
            continue
        if field_id in custom_labels:
            rows.append({"key": key, "label": custom_labels[field_id]})
    return rows


def champs_perso_applicables_par_commerciale(
    db: Session, commercial_ids: list[int]
) -> dict[int, list[dict[str, Any]]]:
    """Champs personnalisés APPLICABLES à chaque commerciale (pour la matrice).

    Même périmètre que la validation serveur de ``replace_surface`` côté
    commercial : l'union des champs actifs applicables aux articles liés
    (``_applicable_custom_ids`` — réutilisé, jamais dupliqué) ; les libellés
    sont résolus ici pour l'affichage. Correctif UI v1.2.1 : extrait de la
    fenêtre dédiée (supprimée) pour servir les cartes de /products/attributes.
    """
    from sqlalchemy import select

    from app.domain.models import Reference
    from app.domain.repositories.product_field import ProductFieldRepository

    field_repo = ProductFieldRepository(db)
    articles_by_commercial: dict[int, list[Reference]] = {cid: [] for cid in commercial_ids}
    if commercial_ids:
        for article in db.scalars(
            select(Reference).where(Reference.commercial_reference_id.in_(commercial_ids))
        ).all():
            articles_by_commercial.setdefault(
                int(article.commercial_reference_id), []
            ).append(article)
    global_fields = list(field_repo.active_fields())
    result: dict[int, list[dict[str, Any]]] = {}
    for cid in commercial_ids:
        articles = articles_by_commercial.get(cid, [])
        if not articles:
            result[cid] = list(global_fields)
            continue
        seen: dict[int, dict[str, Any]] = {}
        for article in articles:
            for field in field_repo.active_fields(
                category_id=article.sous_ensemble_id, reference_id=article.id
            ):
                seen.setdefault(int(field["id"]), field)
        result[cid] = list(seen.values())
    return result


def publication_par_commerciale(
    db: Session,
    reference_ids: list[int],
    custom_fields_by_reference: dict[int, list[dict[str, Any]]],
) -> dict[int, dict[str, Any]]:
    """Matrice + aperçu de CHAQUE référence COMMERCIALE de la fenêtre (GET).

    ``custom_fields_by_reference`` = champs personnalisés ACTIFS applicables à
    chaque commerciale (union des articles liés — même périmètre que la
    validation serveur de ``replace_surface``). Chargement GROUPÉ des politiques
    (2 requêtes quel que soit le nombre de commerciales — jamais de N+1 dans la
    boucle des cartes).
    """
    clean_ids = [int(value) for value in reference_ids if value]
    repo = CommercialReferencePublicationRepository(db)
    sheet_policies = repo.policies_by_reference_ids(clean_ids, SURFACE_PRODUCT_SHEET)
    bundle_policies = repo.policies_by_reference_ids(clean_ids, SURFACE_BUNDLE)
    result: dict[int, dict[str, Any]] = {}
    for reference_id in clean_ids:
        custom_fields = sorted(
            custom_fields_by_reference.get(reference_id, []),
            key=lambda field: (int(field.get("sort_order") or 0), str(field["label"]), int(field["id"])),
        )
        custom_labels = {int(field["id"]): str(field["label"]) for field in custom_fields}
        policy_sheet = sheet_policies.get(reference_id, [])
        policy_bundle = bundle_policies.get(reference_id, [])
        result[reference_id] = {
            "rows": _matrix_rows(policy_sheet, policy_bundle, custom_fields),
            "preview_sheet": _preview_sheet(policy_sheet, custom_labels),
            "preview_bundle": _preview_bundle(policy_bundle, custom_labels),
        }
    return result


def enregistrer_publication_commerciale(
    db: Session, form: Any, user: Any, commercial_reference_id: int
) -> tuple[bool, str]:
    """POST par commerciale : remplace la politique des DEUX surfaces, atomiquement.

    Les deux listes voyagent dans le MÊME formulaire (``sheet_field[]`` /
    ``bundle_field[]``). Toute clé refusée par la liste blanche serveur
    (inconnue, ``sensitive``, ``custom:<id>`` inapplicable — SEC-1) fait
    échouer le POST ENTIER : rollback, politique inchangée sur les deux
    surfaces, message d'erreur propre (jamais de 500). Sinon commit ; le
    journal produit ``commercial_reference_publication_updated`` est émis par
    le repository (une entrée par surface).
    """
    sheet_keys = [str(value) for value in form.getlist("sheet_field[]")]
    bundle_keys = [str(value) for value in form.getlist("bundle_field[]")]
    repo = CommercialReferencePublicationRepository(db)
    try:
        clean_sheet = repo.replace_surface(
            commercial_reference_id, SURFACE_PRODUCT_SHEET, sheet_keys, user
        )
        clean_bundle = repo.replace_surface(
            commercial_reference_id, SURFACE_BUNDLE, bundle_keys, user
        )
    except ValueError as exc:
        db.rollback()
        return False, f"Publication publique refusée : {exc}"
    db.commit()
    return True, (
        "Publication publique de la référence commerciale mise à jour : "
        f"{len(clean_sheet)} donnée(s) visible(s) sur la fiche publique, "
        f"{len(clean_bundle)} dans les bundles."
    )
