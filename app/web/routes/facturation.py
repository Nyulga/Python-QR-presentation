"""Routes HTML : facturation des produits (#4).

Vue dédiée : regroupe les produits par n° de commande / ordre de fabrication et
permet de leur attribuer en masse le statut « Facturé » — statut INDÉPENDANT du
parcours physique (emplacement). Le n° de commande est saisi en Logistique (à
l'expédition) et recopié sur le produit (cf. ``ProductRepository.ship``).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.application.facturation import marquer_facture
from app.core.database import get_db
from app.core.security import normalize_serial, verify_csrf
from app.core.templating import render
from app.domain.constants import ADMIN_ROLES
from app.domain.repositories import ProductRepository
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import redirect_to

router = APIRouter()


@router.get("/facturation", name="facturation")
async def facturation(
    request: Request,
    order_number: str = "",
    ordre_fabrication: str = "",
    msg: str = "",
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    repo = ProductRepository(db)
    products = repo.list_for_invoicing(
        order_number=order_number, ordre_fabrication=ordre_fabrication
    )
    return render(
        request,
        "facturation/index.html",
        {
            "title": "Facturation",
            "user": user,
            "role": user.role,
            "products": products,
            "filters": repo.invoicing_filter_values(),
            "sel_order_number": order_number,
            "sel_ordre_fabrication": ordre_fabrication,
            "count_total": len(products),
            "count_invoiced": sum(1 for p in products if p.get("facture")),
            "message": msg,
        },
    )


@router.post("/facturation/mark", name="facturation_mark")
async def facturation_mark(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    serials = [s for s in (normalize_serial(x) for x in form.getlist("serial[]")) if s]
    facture = str(form.get("facture", "1")).strip() == "1"
    count = marquer_facture(db, user, serials, facture)
    verb = "facturé(s)" if facture else "défacturé(s)"
    params: dict = {"msg": f"{count} produit(s) {verb}."}
    order_number = str(form.get("order_number", "")).strip()
    ordre_fabrication = str(form.get("ordre_fabrication", "")).strip()
    if order_number:
        params["order_number"] = order_number
    if ordre_fabrication:
        params["ordre_fabrication"] = ordre_fabrication
    return redirect_to("/facturation", **params)
