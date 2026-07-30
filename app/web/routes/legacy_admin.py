"""Administration intranet de la base LEGACY — import multi-feuilles (Lot 4B).

Couche : présentation (intranet, superadmin uniquement — D5). Traduit HTTP vers
les cas d'usage ``app/application/legacy/`` et le repository
``app/domain/legacy_repositories/legacy_imports.py``, connecté à la base LEGACY
dédiée via ``legacy_engine()`` — jamais la base principale.

Flux d'import en **2 temps** (annexe fichiers réels — classeurs multi-feuilles) :
1. ``POST /legacy/imports/analyze`` : upload d'un ``.xlsx``/``.xlsm`` → le fichier
   est mis en attente côté serveur (staging, keyé par token) et chaque feuille
   est analysée (entêtes, nb de lignes, colonne n° de série détectée) → écran de
   sélection (cases à cocher par feuille, pré-cochées si n° de série détecté) ;
2. ``POST /legacy/imports/confirm`` : token + feuilles retenues → import (ou
   remplacement d'un jeu existant) puis suppression du fichier en attente.

Si la base Legacy n'est pas configurée (``APSYS_LEGACY_DB_*`` absent), les pages
affichent un état neutre plutôt qu'une erreur. Ce module ne gère QUE l'écriture
(superadmin) ; la consultation (tous rôles) arrive au Lot 4C.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.application.legacy import (
    analyze_workbook,
    delete_legacy_dataset,
    import_selected_sheets,
    replace_selected_sheets,
)
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import verify_csrf
from app.core.templating import render
from app.domain.legacy_db import legacy_engine
from app.domain.legacy_repositories.legacy_imports import SqlLegacyImportRepository
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import filter_int, redirect_to

router = APIRouter()
settings = get_settings()

_ALLOWED_EXTENSIONS = (".xlsx", ".xlsm")


def _repo() -> SqlLegacyImportRepository | None:
    """Repository Legacy sur la base dédiée, ou None si non configurée."""
    engine = legacy_engine()
    return SqlLegacyImportRepository(engine) if engine is not None else None


def _guard(request: Request, db: Session):
    """Superadmin requis (D5) — renvoie l'utilisateur ou une redirection/403."""
    return require_web_user(request, db, permission="legacy.administrer")


@router.get("/legacy/imports", name="legacy_imports")
async def legacy_imports(request: Request, msg: str = "", err: str = "", db: Session = Depends(get_db)):
    """Liste des jeux de données Legacy + formulaire d'import étape 1 (superadmin)."""
    user = _guard(request, db)
    if isinstance(user, RedirectResponse):
        return user
    repo = _repo()
    return render(
        request,
        "legacy/admin.html",
        {
            "title": "Import Legacy",
            "user": user,
            "legacy_enabled": repo is not None,
            "imports": repo.list_imports() if repo is not None else [],
            "message": msg,
            "error": err,
        },
    )


async def _read_upload(form, field: str) -> tuple[bytes | None, str, str]:
    """Lit un fichier `.xlsx`/`.xlsm` uploadé. Renvoie (contenu, nom, erreur)."""
    upload = form.get(field)
    if upload is None or not hasattr(upload, "read"):
        return None, "", "Aucun fichier reçu."
    filename = str(getattr(upload, "filename", "") or "").strip()
    if not filename.lower().endswith(_ALLOWED_EXTENSIONS):
        return None, filename, "Format non reconnu : seuls .xlsx et .xlsm sont acceptés."
    raw = await upload.read(settings.legacy_upload_max_bytes + 1)
    if len(raw) > settings.legacy_upload_max_bytes:
        mb = settings.legacy_upload_max_bytes // (1024 * 1024)
        return None, filename, f"Fichier trop volumineux (max {mb} Mo)."
    if not raw:
        return None, filename, "Le fichier est vide."
    return raw, filename, ""


@router.post("/legacy/imports/analyze", name="legacy_imports_analyze")
async def legacy_imports_analyze(request: Request, db: Session = Depends(get_db)):
    """Étape 1 : upload → staging + analyse des feuilles → écran de sélection."""
    form = await request.form()
    verify_csrf(request, form)
    user = _guard(request, db)
    if isinstance(user, RedirectResponse):
        return user
    repo = _repo()
    if repo is None:
        return redirect_to("/legacy/imports", err="Base Legacy non configurée.")

    replace_id = filter_int(form.get("replace_id", 0))
    # Pour un remplacement, le nom du jeu de données est CONSERVÉ (P2) ; pour un
    # nouvel import, il est saisi et obligatoire.
    if replace_id:
        existing = repo.get_import(replace_id)
        if existing is None:
            return redirect_to("/legacy/imports", err="Jeu de données introuvable.")
        name = existing.name
    else:
        name = str(form.get("name", "")).strip()[:150]
        if not name:
            return redirect_to("/legacy/imports", err="Le nom du jeu de données est obligatoire.")

    raw, filename, error = await _read_upload(form, "legacy_file")
    if error:
        return redirect_to("/legacy/imports", err=error)

    try:
        analyses = analyze_workbook(
            raw,  # type: ignore[arg-type]
            max_rows=settings.legacy_max_rows_per_sheet,
            empty_row_run=settings.legacy_empty_row_run,
        )
    except Exception:
        return redirect_to("/legacy/imports", err="Fichier Excel illisible ou corrompu.")
    if not analyses:
        return redirect_to("/legacy/imports", err="Le classeur ne contient aucune feuille.")

    # Purge best-effort des fichiers en attente expirés, puis mise en attente.
    try:
        repo.purge_expired_staging(settings.legacy_staging_ttl_minutes)
    except Exception:  # pragma: no cover — purge best-effort
        pass
    token = uuid.uuid4().hex[:32] + uuid.uuid4().hex[:4]
    repo.stage_upload(
        token=token, name=name, filename=filename, content=raw,  # type: ignore[arg-type]
        uploaded_by_username=user.username,
    )

    return render(
        request,
        "legacy/analyze.html",
        {
            "title": "Import Legacy — sélection des feuilles",
            "user": user,
            "token": token,
            "dataset_name": name,
            "filename": filename,
            "replace_id": replace_id,
            "sheets": analyses,
        },
    )


@router.post("/legacy/imports/confirm", name="legacy_imports_confirm")
async def legacy_imports_confirm(request: Request, db: Session = Depends(get_db)):
    """Étape 2 : feuilles retenues → import (ou remplacement) + purge du staging."""
    form = await request.form()
    verify_csrf(request, form)
    user = _guard(request, db)
    if isinstance(user, RedirectResponse):
        return user
    repo = _repo()
    if repo is None:
        return redirect_to("/legacy/imports", err="Base Legacy non configurée.")

    token = str(form.get("token", "")).strip()
    staged = repo.get_staged_upload(token) if token else None
    if staged is None:
        return redirect_to(
            "/legacy/imports",
            err="Fichier en attente introuvable ou expiré. Recommencez l'import.",
        )

    selected = [str(s).strip() for s in form.getlist("sheets[]") if str(s).strip()]
    if not selected:
        # On garde le fichier en attente : l'utilisateur peut revenir choisir.
        return redirect_to("/legacy/imports", err="Aucune feuille sélectionnée.")

    replace_id = filter_int(form.get("replace_id", 0))
    try:
        if replace_id:
            report = replace_selected_sheets(
                repo, replace_id, filename=staged.filename,
                imported_by_username=user.username, file_bytes=staged.content,
                selected_sheets=selected, max_rows=settings.legacy_max_rows_per_sheet,
                empty_row_run=settings.legacy_empty_row_run,
            )
            if report is None:
                return redirect_to("/legacy/imports", err="Jeu de données introuvable.")
            repo.delete_staged_upload(token)
            # Une réimportation qui perdrait des corrections en silence est
            # exactement le défaut que ce lot corrige : le bilan est ANNONCÉ, et
            # les orphelines sont consultables dans /legacy/corrections.
            message = "Jeu de données remplacé."
            if report.reapplied:
                message += f" {report.reapplied} correction(s) réappliquée(s)."
            if report.resorbed:
                message += (
                    f" {report.resorbed} correction(s) résorbée(s) "
                    "(le classeur porte désormais la valeur corrigée)."
                )
            if report.orphaned:
                return redirect_to(
                    "/legacy/imports",
                    msg=message,
                    err=(
                        f"{report.orphaned} correction(s) n'ont pas pu être "
                        "réappliquée(s) : elles sont conservées et détaillées dans "
                        "« Corrections Legacy »."
                    ),
                )
            return redirect_to("/legacy/imports", msg=message)

        created = import_selected_sheets(
            repo, name=staged.name, filename=staged.filename,
            imported_by_username=user.username, file_bytes=staged.content,
            selected_sheets=selected, max_rows=settings.legacy_max_rows_per_sheet,
            empty_row_run=settings.legacy_empty_row_run,
        )
        repo.delete_staged_upload(token)
        return redirect_to(
            "/legacy/imports",
            msg=f"Jeu de données « {created.name} » importé "
            f"({created.row_count} ligne(s), {len(selected)} feuille(s)).",
        )
    except Exception:
        # Le fichier en attente est conservé (l'utilisateur peut réessayer).
        return redirect_to("/legacy/imports", err="Import impossible : fichier illisible.")


@router.post("/legacy/imports/{import_id}/delete", name="legacy_imports_delete")
async def legacy_imports_delete(request: Request, import_id: int, db: Session = Depends(get_db)):
    """Supprime un jeu de données Legacy (ses lignes partent en cascade)."""
    form = await request.form()
    verify_csrf(request, form)
    user = _guard(request, db)
    if isinstance(user, RedirectResponse):
        return user
    repo = _repo()
    if repo is None:
        return redirect_to("/legacy/imports", err="Base Legacy non configurée.")

    deleted = delete_legacy_dataset(repo, import_id, acting_username=user.username)
    if not deleted:
        return redirect_to("/legacy/imports", err="Jeu de données introuvable.")
    return redirect_to("/legacy/imports", msg="Jeu de données supprimé.")
