"""Routes HTML : fenêtre « Références commerciales » (mission v1.2.0).

Couche : présentation intranet. Catalogue PLAT des identités publiques : cartes
liste/ajout/édition/archivage/suppression + sections « Plaque signalétique » et
« Publication publique » (déménagées des cartes référence ARTICLE de
/products/attributes — mêmes principes, mêmes permissions : structure du
catalogue sous ``referentiel.gerer``, matrice de publication sous
``produits.modifier``). La logique métier vit dans les repositories et les
transactions dans ``app/application/catalogue`` / ``app/application/settings``.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.application.catalogue import (
    archiver_reference_commerciale,
    enregistrer_publication_commerciale,
    enregistrer_references_commerciales,
    publication_par_commerciale,
    supprimer_reference_commerciale,
)
from app.application.settings import enregistrer_specs_plaque_commerciale
from app.core.database import get_db
from app.core.security import verify_csrf
from app.core.templating import render
from app.domain.models import Reference
from app.domain.repositories import CommercialReferenceRepository, NameplateRepository
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import filter_int, redirect_to

router = APIRouter()

_PAGE_PATH = "/products/commercial-references"


def _redirect_window(msg: str) -> RedirectResponse:
    return redirect_to(_PAGE_PATH, msg=msg)


def _custom_fields_by_commercial(
    db: Session, commercial_ids: list[int]
) -> dict[int, list[dict[str, Any]]]:
    """Champs personnalisés APPLICABLES à chaque commerciale (pour la matrice).

    Même périmètre que la validation serveur de ``replace_surface`` côté
    commercial : l'union des champs actifs applicables aux articles liés
    (``_applicable_custom_ids`` — réutilisé, jamais dupliqué) ; les libellés
    sont résolus ici pour l'affichage.
    """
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
    global_fields = [f for f in field_repo.active_fields()]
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


@router.get("/products/commercial-references", name="commercial_references")
async def commercial_references(request: Request, msg: str = "", db: Session = Depends(get_db)):
    """Fenêtre d'administration du catalogue commercial (cartes + sections publiques)."""
    user = require_web_user(request, db, permission="produits.modifier")
    if isinstance(user, RedirectResponse):
        return user

    repo = CommercialReferenceRepository(db)
    references = repo.list_all(include_inactive=True)
    commercial_ids = [int(ref["id"]) for ref in references]
    # Nombre d'articles liés par commerciale (affiché sur la carte, bloque la
    # suppression) — une requête groupée.
    usage_by_id: dict[int, int] = {cid: 0 for cid in commercial_ids}
    if commercial_ids:
        rows = db.execute(
            select(Reference.commercial_reference_id, func.count())
            .where(Reference.commercial_reference_id.in_(commercial_ids))
            .group_by(Reference.commercial_reference_id)
        ).all()
        usage_by_id.update({int(cid): int(count) for cid, count in rows})
    nameplate_specs = NameplateRepository(db).specs_by_commercial_reference_ids(commercial_ids)
    publication = publication_par_commerciale(
        db, commercial_ids, _custom_fields_by_commercial(db, commercial_ids)
    )
    return render(
        request,
        "product/commercial_references.html",
        {
            "title": "Références commerciales",
            "user": user,
            "role": user.role,
            "message": msg,
            "commercial_references": references,
            "usage_by_id": usage_by_id,
            "nameplate_specs_by_commercial": nameplate_specs,
            "publication_by_commercial": publication,
        },
    )


@router.post("/products/commercial-references", name="commercial_references_save")
async def commercial_references_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="referentiel.gerer")
    if isinstance(user, RedirectResponse):
        return user

    result = enregistrer_references_commerciales(db, form, user)
    parts: list[str] = []
    if result["new_reference"]:
        parts.append("1 référence commerciale ajoutée.")
    if result["renamed"]:
        parts.append(f"{result['renamed']} référence(s) commerciale(s) mise(s) à jour.")
    return _redirect_window(" ".join(parts) or "Aucune modification detectee.")


@router.post("/products/commercial-references/delete", name="commercial_reference_delete")
async def commercial_reference_delete(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="referentiel.gerer")
    if isinstance(user, RedirectResponse):
        return user

    result = supprimer_reference_commerciale(db, form, user)
    if result["deleted"]:
        return _redirect_window(f"Référence commerciale {result['label']} supprimée.")
    if result["label"] and result["usage_count"]:
        return _redirect_window(
            f"Suppression impossible : la référence commerciale {result['label']} est "
            f"portée par {result['usage_count']} référence(s) article. "
            "Réaffecte les articles ou archive-la."
        )
    return _redirect_window("Référence commerciale introuvable.")


@router.post("/products/commercial-references/archive", name="commercial_reference_archive")
async def commercial_reference_archive(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="referentiel.gerer")
    if isinstance(user, RedirectResponse):
        return user

    changed, is_active = archiver_reference_commerciale(db, form, user)
    label = "réactivée" if is_active else "archivée"
    return _redirect_window(
        f"Référence commerciale {label}." if changed else "Référence commerciale introuvable."
    )


@router.post(
    "/products/commercial-references/nameplate", name="commercial_reference_nameplate_save"
)
async def commercial_reference_nameplate_save(request: Request, db: Session = Depends(get_db)):
    """Enregistre les lignes « Conformité » de plaque d'une commerciale (#6, v1.2.0)."""
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="referentiel.gerer")
    if isinstance(user, RedirectResponse):
        return user

    commercial_id = filter_int(form.get("commercial_id", 0))
    if not commercial_id or CommercialReferenceRepository(db).by_id(commercial_id) is None:
        return _redirect_window("Référence commerciale introuvable.")
    count = enregistrer_specs_plaque_commerciale(db, form, user, commercial_id)
    return _redirect_window(
        f"Plaque signalétique : {count} ligne(s) enregistrée(s)."
        if count
        else "Plaque signalétique : aucune ligne (section masquée)."
    )


@router.post(
    "/products/commercial-references/publication", name="commercial_reference_publication_save"
)
async def commercial_reference_publication_save(request: Request, db: Session = Depends(get_db)):
    """Enregistre la « Publication publique » d'une commerciale (§21, v1.2.0).

    Un POST par carte, les DEUX surfaces dans le même formulaire (matrice Fiche
    publique/QR · Bundle). Permission ``produits.modifier`` — celle de la
    matrice historique (les autres POST restent sur ``referentiel.gerer``,
    périmètre structure du catalogue). Une clé refusée par la liste blanche
    serveur (SEC-1) → message d'erreur propre, politique inchangée, jamais de 500.
    """
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="produits.modifier")
    if isinstance(user, RedirectResponse):
        return user

    commercial_id = filter_int(form.get("commercial_id", 0))
    if not commercial_id:
        return _redirect_window("Référence commerciale introuvable.")
    _ok, message = enregistrer_publication_commerciale(db, form, user, commercial_id)
    return _redirect_window(message)

