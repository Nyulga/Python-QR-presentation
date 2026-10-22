"""Cas d'usage : références COMMERCIALES du catalogue (mission v1.2.0).

Couche : application. Module métier : catalogue — références commerciales
(catalogue PLAT des identités publiques). Portent la transaction des mutations
de la fenêtre « Références commerciales » : enregistrement (ajout/renommage),
archivage, suppression (bloquée si des articles portent la commerciale).

Effets de bord : écritures BD (références commerciales, journal) + commit/rollback.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.domain.repositories import CommercialReferenceRepository, ProductLogger


def _to_int(value: Any) -> int:
    try:
        return int(str(value or "0").strip() or "0")
    except (TypeError, ValueError):
        return 0


def enregistrer_references_commerciales(db: Session, form, user) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    """Ajoute / renomme des références commerciales (fenêtre d'administration).

    Formulaire attendu (même patron que les cartes article) :
      - ajout : ``new_commercial_code`` + ``new_commercial_designation`` ;
      - renommage : ``commercial_id[]`` + ``commercial_code_<id>`` +
        ``commercial_designation_<id>``.
    Un code en doublon (unicité du catalogue commercial) est ignoré : la
    commerciale existante n'est pas écrasée (``add``/``update`` renvoient
    None/False). Commit en fin de cas d'usage.
    """
    repo = CommercialReferenceRepository(db)
    result: dict[str, Any] = {"new_reference": False, "renamed": 0}
    for raw_id in form.getlist("commercial_id[]"):
        commercial_id = _to_int(raw_id)
        if not commercial_id:
            continue
        code = str(form.get(f"commercial_code_{commercial_id}", "")).strip()
        designation = str(form.get(f"commercial_designation_{commercial_id}", "")).strip()
        if code and repo.update(commercial_id, code, designation):
            result["renamed"] += 1
    new_code = str(form.get("new_commercial_code", "")).strip()
    if new_code:
        created = repo.add(new_code, str(form.get("new_commercial_designation", "")).strip())
        result["new_reference"] = bool(created)
    ProductLogger(db).log(user, "*", "commercial_references_updated", None, result)
    db.commit()
    return result


def supprimer_reference_commerciale(db: Session, form, user) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    """Supprime une commerciale si aucun article ne la porte ; sinon rollback."""
    repo = CommercialReferenceRepository(db)
    deleted, code, usage_count = repo.delete_unused(_to_int(form.get("commercial_id", "0")))
    result = {"deleted": deleted, "label": code, "usage_count": usage_count}
    if deleted:
        ProductLogger(db).log(
            user, "*", "commercial_reference_deleted", {"code": code}, None
        )
        db.commit()
    else:
        db.rollback()
    return result


def archiver_reference_commerciale(db: Session, form, user) -> tuple[bool, bool]:  # type: ignore[no-untyped-def]
    """Archive (is_active=0) ou réactive (=1) une commerciale, puis commit.

    Retour : ``(changed, is_active)`` — même contrat que le catalogue article.
    """
    commercial_id = _to_int(form.get("commercial_id", "0"))
    is_active = str(form.get("commercial_active", "0")).strip() == "1"
    changed = CommercialReferenceRepository(db).set_active(commercial_id, is_active)
    if changed:
        ProductLogger(db).log(
            user,
            "*",
            "commercial_reference_archived" if not is_active else "commercial_reference_restored",
            None,
            {"commercial_reference_id": commercial_id, "is_active": is_active},
        )
    db.commit()
    return changed, is_active
