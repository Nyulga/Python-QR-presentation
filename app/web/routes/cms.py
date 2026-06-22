"""Routes HTML : CMS scinde en deux modules (handoff §5).

- CMS site **public** (`/cms/public`) : gestion de la publication des numeros de
  serie sur le site public innled.fr (visibilite par numero). Un numero masque
  est exclu de la base miroir a la prochaine synchronisation.
- CMS site **intranet** (`/cms/intranet`) : portail editorial interne. La gestion
  des contenus est assuree par le CMS Directus integre ; le module editorial
  natif (tableau de bord, contenus, editeur riche, mediatheque) est prevu dans
  une iteration ulterieure.

Reserve au superadmin (coherent avec la Synchronisation SQL).
"""

from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse, Response

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import normalize_serial, verify_csrf
from app.core.templating import render
from app.domain.repositories import AppSettingRepository, ProductRepository
from app.domain.repositories.cms import CmsContentRepository, CmsMediaRepository

from app.web.routes.common import redirect_to, require_web_user

router = APIRouter()
settings = get_settings()

CMS_PUBLIC_ROLES = ("superadmin",)
CMS_PUBLIC_LIST_LIMIT = 200


def _public_base(db: Session) -> str:
    base = AppSettingRepository(db).public_base_url(settings.mirror_base_url) or settings.base_url
    return str(base or "").rstrip("/")


@router.get("/cms/intranet", name="cms_intranet")
async def cms_intranet(
    request: Request, edit: str = "", msg: str = "", db: Session = Depends(get_db)
):
    user = require_web_user(request, db, CMS_PUBLIC_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    cms = CmsContentRepository(db)
    counts = cms.counts_by_status()
    contents = cms.list()
    editing = cms.get(int(edit)) if str(edit).isdigit() else None
    media = CmsMediaRepository(db).list()
    return render(
        request,
        "cms/intranet.html",
        {
            "title": "CMS site intranet",
            "user": user,
            "role": user.role,
            "message": msg,
            "directus_admin_url": settings.directus_admin_url,
            "counts": counts,
            "contents": contents,
            "total_contents": len(contents),
            "editing": editing,
            "content_types": CmsContentRepository.CONTENT_TYPES,
            "statuses": CmsContentRepository.STATUSES,
            "media": media,
            "media_count": len(media),
        },
    )


@router.post("/cms/intranet/media/upload", name="cms_intranet_media_upload")
async def cms_intranet_media_upload(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, CMS_PUBLIC_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    upload = form.get("media_file")
    if upload is None or not getattr(upload, "filename", ""):
        return redirect_to("/cms/intranet", msg="Aucun fichier selectionne.")
    content = await upload.read()
    content_type = str(getattr(upload, "content_type", "") or "").split(";")[0].strip().lower()
    media_repo = CmsMediaRepository(db)
    ok, message = media_repo.validate(content_type, len(content or b""))
    if not ok:
        return redirect_to("/cms/intranet", msg=message)
    media_repo.create(getattr(upload, "filename", "media"), content_type, content, user)
    db.commit()
    return redirect_to("/cms/intranet", msg="Media ajoute a la mediatheque.")


@router.post("/cms/intranet/media/delete", name="cms_intranet_media_delete")
async def cms_intranet_media_delete(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, CMS_PUBLIC_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    media_id = str(form.get("media_id", "") or "").strip()
    if media_id.isdigit():
        CmsMediaRepository(db).delete(int(media_id))
        db.commit()
    return redirect_to("/cms/intranet", msg="Media supprime.")


@router.get("/cms/intranet/media/{media_id}", name="cms_intranet_media_serve")
async def cms_intranet_media_serve(request: Request, media_id: int, db: Session = Depends(get_db)):
    user = require_web_user(request, db, CMS_PUBLIC_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    media = CmsMediaRepository(db).get_content(media_id)
    if media is None or media.get("content") is None:
        return Response("Media introuvable.", status_code=404, media_type="text/plain")
    filename = quote(str(media.get("filename") or "media"))
    return Response(
        content=media["content"],
        media_type=str(media.get("content_type") or "application/octet-stream"),
        headers={"Content-Disposition": f"inline; filename*=UTF-8''{filename}"},
    )


@router.post("/cms/intranet/save", name="cms_intranet_save")
async def cms_intranet_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, CMS_PUBLIC_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    cms = CmsContentRepository(db)
    data = {
        key: str(form.get(key, "") or "")
        for key in ("title", "slug", "content_type", "status", "body")
    }
    content_id = str(form.get("content_id", "") or "").strip()
    if content_id.isdigit() and cms.update(int(content_id), data, user):
        message = "Contenu mis a jour."
    else:
        cms.create(data, user)
        message = "Contenu cree."
    db.commit()
    return redirect_to("/cms/intranet", msg=message)


@router.post("/cms/intranet/status", name="cms_intranet_status")
async def cms_intranet_status(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, CMS_PUBLIC_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    content_id = str(form.get("content_id", "") or "").strip()
    status = str(form.get("status", "") or "").strip()
    if content_id.isdigit():
        CmsContentRepository(db).set_status(int(content_id), status, user)
        db.commit()
    return redirect_to("/cms/intranet", msg="Statut du contenu mis a jour.")


@router.post("/cms/intranet/delete", name="cms_intranet_delete")
async def cms_intranet_delete(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, CMS_PUBLIC_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    content_id = str(form.get("content_id", "") or "").strip()
    if content_id.isdigit():
        CmsContentRepository(db).delete(int(content_id))
        db.commit()
    return redirect_to("/cms/intranet", msg="Contenu supprime.")


@router.get("/cms/public", name="cms_public")
async def cms_public(request: Request, msg: str = "", db: Session = Depends(get_db)):
    user = require_web_user(request, db, CMS_PUBLIC_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    products = ProductRepository(db)
    app_settings = AppSettingRepository(db)
    hidden = set(app_settings.cms_public_hidden_serials())
    total_active = products.count_active()
    public_base = _public_base(db)

    items = []
    for row in products.active_list(limit=CMS_PUBLIC_LIST_LIMIT):
        serial = str(row.get("serial") or "")
        items.append(
            {
                "serial": serial,
                "produit": row.get("produit") or "",
                "product_family": row.get("product_family") or "",
                "statut": row.get("statut") or "",
                "public_url": f"{public_base}/product?sn={serial}",
                "hidden": serial.strip().upper() in hidden,
            }
        )

    return render(
        request,
        "cms/public.html",
        {
            "title": "CMS site public",
            "user": user,
            "role": user.role,
            "message": msg,
            "items": items,
            "total_active": total_active,
            "total_published": max(0, total_active - len(hidden)),
            "total_hidden": len(hidden),
        },
    )


@router.post("/cms/public/visibility", name="cms_public_visibility")
async def cms_public_visibility(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, CMS_PUBLIC_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    serial = normalize_serial(form.get("serial", ""))
    if not serial:
        return redirect_to("/cms/public", msg="Numero de serie manquant.")
    hidden = AppSettingRepository(db).toggle_cms_public_hidden_serial(serial, user)
    db.commit()
    message = (
        f"{serial} masque du site public (exclu a la prochaine synchronisation)."
        if hidden
        else f"{serial} de nouveau publie sur le site public."
    )
    return redirect_to("/cms/public", msg=message)
