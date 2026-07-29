"""Routes HTML : formulaire SAV public."""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.auth import current_user
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.logging import record_security_event
from app.core.rate_limit import RateLimiter
from app.core.uow import transaction
from app.core.security import (
    is_valid_serial,
    normalize_serial,
    verify_csrf,
)
from app.core.templating import render, route_path
from app.domain.repositories import (
    AppSettingRepository,
    ProductLogger,
    ProductRepository,
    SavRepository,
)

from app.web.routes.access_control import _public_feature_requires_login, _remember_login_redirect
from app.web.routes.routing import redirect_to

router = APIRouter()
settings = get_settings()

sav_limiter = RateLimiter(settings.sav_attempts_per_window, settings.sav_window_seconds)

# RFC 5321 pratique : local-part @ domaine . tld≥2 char. Rejette les formes triviales.
_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")
_PHONE_RE = re.compile(r"[0-9 +().\-]{0,50}")


def _sav_surface_enabled(db: Session, app_settings: Settings) -> bool:
    """Le formulaire public ``/sav`` est-il ouvert sans connexion ? (R-2, lot G)

    Lit la valeur EFFECTIVE : reglage en base s'il a ete enregistre une fois,
    sinon repli sur la variable d'environnement. Sans ce passage par le
    repository, la case cochee dans les Reglages ne changerait rien — un
    interrupteur d'interface qui ne commande rien est pire que pas
    d'interrupteur. Regle de precedence : ``AppSettingRepository.public_sav_enabled``.
    """

    return AppSettingRepository(db).public_sav_enabled(app_settings.public_sav_enabled)


@router.get("/sav", name="sav")
async def sav_form(
    request: Request,
    sn: str = "",
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    if _public_feature_requires_login(_sav_surface_enabled(db, settings), settings.require_authentication) and not current_user(request, db):
        _remember_login_redirect(request, route_path("/sav", sn=normalize_serial(sn)))
        return redirect_to("/")
    return render(request, "sav/form.html", {"title": "Demande SAV", "serial": normalize_serial(sn)})


@router.post("/sav", name="sav_submit")
async def sav_submit(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    if _public_feature_requires_login(_sav_surface_enabled(db, settings), settings.require_authentication) and not current_user(request, db):
        record_security_event("sav_public_disabled", request=request, message="Soumission SAV refusee (surface publique desactivee).")
        raise HTTPException(status_code=401, detail="Connexion requise.")

    form = await request.form()
    verify_csrf(request, form)
    serial = normalize_serial(form.get("serial", ""))
    name = str(form.get("nom", "")).strip()
    email = str(form.get("email", "")).strip()
    phone = str(form.get("telephone", "")).strip()
    problem = str(form.get("probleme", "")).strip()
    honeypot = str(form.get("website", "")).strip()
    client_ip = request.client.host if request.client else "unknown"
    logger = ProductLogger(db)

    if honeypot:
        with transaction(db):
            logger.log(None, serial or "*", "sav_abuse", None, {"reason": "honeypot"}, ip_address=client_ip)
        record_security_event("sav_abuse_honeypot", request=request, message="Honeypot SAV rempli.")
        raise HTTPException(status_code=400, detail="Demande refusee.")
    if not sav_limiter.allow(f"sav:{client_ip}"):
        with transaction(db):
            logger.log(None, serial or "*", "sav_abuse", None, {"reason": "rate_limit"}, ip_address=client_ip)
        record_security_event("sav_rate_limited", request=request, message="Rate-limit demandes SAV.")
        raise HTTPException(status_code=429, detail="Trop de demandes SAV. Reessaie plus tard.")
    if not serial or not is_valid_serial(serial) or not name or not email or not problem:
        raise HTTPException(status_code=400, detail="Demande SAV incomplete.")
    if len(name) > 150 or len(email) > 190 or len(phone) > 50 or len(problem) > 2000:
        raise HTTPException(status_code=400, detail="Demande SAV trop longue.")
    if len(problem) < 10:
        raise HTTPException(status_code=400, detail="Description SAV trop courte.")
    if not _EMAIL_RE.fullmatch(email):
        raise HTTPException(status_code=400, detail="Adresse email invalide.")
    if phone and not _PHONE_RE.fullmatch(phone):
        raise HTTPException(status_code=400, detail="Telephone invalide.")
    if not ProductRepository(db).find_active_by_serial(serial):
        raise HTTPException(status_code=404, detail="Numero de serie introuvable.")

    with transaction(db):
        SavRepository(db).create(
            {
                "serial": serial,
                "nom": name,
                "email": email,
                "telephone": phone,
                "probleme": problem,
            }
        )
        logger.log(None, serial, "sav_created", None, {"serial": serial}, ip_address=client_ip)
    return render(request, "sav/success.html", {"title": "SAV envoye", "serial": serial})
