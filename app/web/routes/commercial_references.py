"""Routes HTML : plaque + publication de la référence COMMERCIALE (v1.2.x).

Couche : présentation intranet. Correctif UI v1.2.1 (retour PO 2026-10-22) : la
fenêtre dédiée « Références commerciales » est SUPPRIMÉE — tout vit sur les
cartes référence article de « Références et fiche interne »
(/products/attributes), par sous-ensemble comme avant. Ne restent ici que les
deux POST des sections « Plaque signalétique » et « Publication publique »,
désormais portées par la carte article mais qui lisent/écrivent les données de
la COMMERCIALE liée (``commercial_id``). Permissions inchangées : plaque sous
``referentiel.gerer``, matrice sous ``produits.modifier``. La logique métier
vit dans les repositories et les transactions dans ``app/application``.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.application.catalogue import enregistrer_publication_commerciale
from app.application.settings import enregistrer_specs_plaque_commerciale
from app.core.database import get_db
from app.core.security import verify_csrf
from app.domain.repositories import CommercialReferenceRepository
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import filter_int, redirect_to

router = APIRouter()


def _redirect_attributes(form: Any, msg: str) -> RedirectResponse:
    """Retour sur la carte d'origine de /products/attributes (contexte conservé)."""
    params: dict = {"msg": msg}
    fid = filter_int(form.get("product_family_id", 0))
    if fid:
        params["product_family_id"] = fid
    cid = filter_int(form.get("category_id", 0))
    if cid:
        params["category_id"] = cid
    rid = filter_int(form.get("reference_id", 0))
    if rid:
        params["reference_id"] = rid
    return redirect_to("/products/attributes", **params)


@router.post(
    "/products/commercial-references/nameplate", name="commercial_reference_nameplate_save"
)
async def commercial_reference_nameplate_save(request: Request, db: Session = Depends(get_db)):
    """Enregistre les lignes « Conformité » de plaque de la commerciale liée (#6)."""
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="referentiel.gerer")
    if isinstance(user, RedirectResponse):
        return user

    commercial_id = filter_int(form.get("commercial_id", 0))
    if not commercial_id or CommercialReferenceRepository(db).by_id(commercial_id) is None:
        return _redirect_attributes(form, "Référence commerciale introuvable.")
    count = enregistrer_specs_plaque_commerciale(db, form, user, commercial_id)
    return _redirect_attributes(
        form,
        f"Plaque signalétique : {count} ligne(s) enregistrée(s)."
        if count
        else "Plaque signalétique : aucune ligne (section masquée).",
    )


@router.post(
    "/products/commercial-references/publication", name="commercial_reference_publication_save"
)
async def commercial_reference_publication_save(request: Request, db: Session = Depends(get_db)):
    """Enregistre la « Publication publique » de la commerciale liée (§21).

    Un POST par carte article, les DEUX surfaces dans le même formulaire
    (matrice Fiche publique/QR · Bundle). Permission ``produits.modifier`` —
    celle de la matrice historique. Une clé refusée par la liste blanche serveur
    (SEC-1) → message d'erreur propre, politique inchangée, jamais de 500.
    """
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="produits.modifier")
    if isinstance(user, RedirectResponse):
        return user

    commercial_id = filter_int(form.get("commercial_id", 0))
    if not commercial_id:
        return _redirect_attributes(form, "Référence commerciale introuvable.")
    _ok, message = enregistrer_publication_commerciale(db, form, user, commercial_id)
    return _redirect_attributes(form, message)
