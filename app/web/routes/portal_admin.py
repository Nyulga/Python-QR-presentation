"""Administration intranet du portail client — « Accès clients » (Lot 5, spec §13).

Couche : présentation (intranet, superadmin uniquement). Traduit HTTP vers les
cas d'usage `app/application/portal/` (déjà écrits au Lot 2 : chaque action y
journalise elle-même dans `portal_audit_logs`) et vers les repositories
`app/domain/portal_repositories/portal_*.py`, connectés à la base PORTAIL
dédiée via `portal_engine()` — jamais la base principale. Ce paquet est
délibérément SÉPARÉ de `app/domain/repositories/` (garde-fou Lot 6, cf. son
propre docstring) : importer un repository portail ne doit jamais entraîner
l'exécution de l'agrégateur `app/domain/repositories/__init__.py`.

Composition volontairement inline (repos/services reconstruits par requête,
connexions déjà mises en pool par `portal_engine()`) : ce module est le seul
consommateur, un fichier de composition séparé serait une abstraction gratuite
(SKILL.md §22). Si le portail n'est pas configuré (`APSYS_PORTAL_DB_*` absent),
les pages affichent un état neutre plutôt qu'une erreur — contrairement à
l'app publique, l'intranet n'a pas besoin de cacher l'existence de la
fonctionnalité à un superadmin authentifié.

Vérification d'existence AVANT attribution (spec §7, arbitrage A10) : la série
saisie est cherchée dans la base PRINCIPALE (ProductRepository/BundleRepository,
`db` intranet standard) avant toute écriture dans la base portail.

Journal interne (arbitrage A4, révisé lors de l'implémentation) : chaque action
d'administration produit une ligne `_logger.warning(...)` avec acteur/cible —
même convention que `users.py` (`password_reset`, `user_deleted`), pas
`record_security_event` (réservé aux tentatives REFUSÉES, sémantique
différente d'un CRUD légitime). `portal_audit_logs` (base portail) reste la
source d'audit structurée, déjà alimentée par les services du Lot 2.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.application.portal.administration import PortalAccountAdministrationService
from app.application.portal.asset_access import PortalAssetAccessService
from app.application.portal.audit import PortalAuditService
from app.application.portal.organization_clients import PortalOrganizationClientService
from app.core.database import get_db
from app.core.security import normalize_serial, verify_csrf
from app.core.templating import render
from app.domain.portal.errors import (
    AccessNotFoundError,
    AccountNotFoundError,
    AssetAlreadyGrantedError,
    ClientMappingNotFoundError,
    OrganizationNotFoundError,
    UsernameAlreadyExistsError,
    UsernameInvalidError,
)
from app.domain.portal.rules import ASSET_TYPE_PRODUCT, ASSET_TYPES
from app.domain.portal_db import portal_engine
from app.domain.repositories.bundle import BundleRepository
from app.domain.repositories.client import ClientRepository
from app.domain.portal_repositories.portal_accounts import SqlPortalAccountRepository
from app.domain.portal_repositories.portal_asset_access import SqlPortalAssetAccessRepository
from app.domain.portal_repositories.portal_audit import SqlPortalAuditRepository
from app.domain.portal_repositories.portal_organization_clients import (
    SqlPortalOrganizationClientRepository,
)
from app.domain.portal_repositories.portal_organizations import SqlPortalOrganizationRepository
from app.domain.portal_repositories.portal_sessions import SqlPortalSessionRepository
from app.domain.repositories.product import ProductRepository
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import filter_int, redirect_to

router = APIRouter()
_logger = logging.getLogger(__name__)

_TEMP_PASSWORD_SESSION_KEY = "portal_temp_password"


def _portal_services():
    """Repos + services portail sur la base dédiée, ou None si non configurée."""

    engine = portal_engine()
    if engine is None:
        return None
    organizations = SqlPortalOrganizationRepository(engine)
    accounts = SqlPortalAccountRepository(engine)
    sessions = SqlPortalSessionRepository(engine)
    access = SqlPortalAssetAccessRepository(engine)
    audit_repo = SqlPortalAuditRepository(engine)
    audit = PortalAuditService(audit_repo)
    client_mappings = SqlPortalOrganizationClientRepository(engine)
    return {
        "organizations": organizations,
        "accounts": accounts,
        "asset_access": access,
        "audit_repo": audit_repo,
        "admin": PortalAccountAdministrationService(organizations, accounts, sessions, audit),
        "assets": PortalAssetAccessService(access, audit),
        # Normaliseur INJECTÉ (registre intranet) — jamais importé côté application/portal
        # (garde-fou test_portal_architecture.py) ; cf. docstring organization_clients.py.
        "client_mappings": PortalOrganizationClientService(
            client_mappings, audit, normalize_client=ClientRepository.normalize
        ),
    }


def _guard(request: Request, db: Session):
    """Superadmin requis ; renvoie l'utilisateur ou une redirection/erreur."""

    return require_web_user(request, db, permission="portail.administrer")


def _stash_temp_password(request: Request, account_id: int, *, username: str, password: str) -> None:
    """Range le mot de passe temporaire, keyé par compte (affichage UNIQUE).

    Correctif Lot 6 : une clé de session UNIQUE (au lieu d'un dict par
    ``account_id``) faisait qu'une 2e action admin (créer/réinitialiser un
    AUTRE compte) avant le rendu de la 1re écrasait silencieusement son mot de
    passe temporaire — perdu, jamais affiché, compte orphelin. Le keyage par
    compte permet à plusieurs actions quasi simultanées (deux onglets) de
    coexister sans se marcher dessus ; chaque page ne pop QUE l'entrée du
    compte qu'elle affiche réellement.
    """

    pending = dict(request.session.get(_TEMP_PASSWORD_SESSION_KEY) or {})
    pending[str(account_id)] = {"username": username, "password": password}
    request.session[_TEMP_PASSWORD_SESSION_KEY] = pending


def _pop_temp_password_for(request: Request, account_ids: list[int]) -> dict | None:
    """Lit puis SUPPRIME le mot de passe temporaire d'UN des comptes affichés
    sur la page courante (le premier trouvé) — laisse les autres entrées
    intactes pour une page/onglet différent."""

    pending = dict(request.session.get(_TEMP_PASSWORD_SESSION_KEY) or {})
    for account_id in account_ids:
        key = str(account_id)
        if key in pending:
            entry = pending.pop(key)
            request.session[_TEMP_PASSWORD_SESSION_KEY] = pending
            return entry
    return None


def _resolve_asset_reference(db: Session, asset_type: str, normalized_serial: str) -> str | None:
    """Vérifie l'existence en base PRINCIPALE (spec §7/A10) ; None si absente.

    Renvoie une référence informative (`product:<id>` / `bundle:<serial>`) à
    des fins de traçabilité, jamais utilisée pour l'autorisation elle-même.
    """

    if asset_type == ASSET_TYPE_PRODUCT:
        product = ProductRepository(db).find_active_by_serial(normalized_serial)
        return f"product:{product.id}" if product is not None else None
    bundle = BundleRepository(db).find_by_serial(normalized_serial)
    return f"bundle:{bundle['serial']}" if bundle is not None else None


# ---------------------------------------------------------------------------
# Index — liste des entreprises + création
# ---------------------------------------------------------------------------


@router.get("/admin/portal", name="admin_portal_index")
async def admin_portal_index(request: Request, msg: str = "", db: Session = Depends(get_db)):
    user = _guard(request, db)
    if isinstance(user, RedirectResponse):
        return user

    services = _portal_services()
    organizations = []
    if services is not None:
        for organization in services["organizations"].list_all():
            organizations.append(
                {
                    "organization": organization,
                    "account_count": len(
                        services["accounts"].list_for_organization(organization.id)
                    ),
                    "active_asset_count": services["asset_access"].count_active_for_organization(
                        organization.id
                    ),
                }
            )
    return render(
        request,
        "admin/portal_index.html",
        {
            "title": "Accès clients",
            "user": user,
            "role": user.role,
            "message": msg,
            "portal_configured": services is not None,
            "organizations": organizations,
        },
    )


@router.post("/admin/portal/organizations", name="admin_portal_organization_create")
async def admin_portal_organization_create(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = _guard(request, db)
    if isinstance(user, RedirectResponse):
        return user
    services = _portal_services()
    if services is None:
        return redirect_to("/admin/portal", msg="Base portail non configurée.")

    display_name = str(form.get("display_name", "")).strip()
    if not display_name:
        return redirect_to("/admin/portal", msg="Nom d'entreprise requis.")
    organization = services["admin"].create_organization(
        display_name, created_by_user_id=user.id
    )
    _logger.warning(
        "portal_organization_created actor=%s organization=%s (id=%s)",
        user.username, organization.display_name, organization.id,
    )
    return redirect_to("/admin/portal", msg=f"Entreprise « {organization.display_name} » créée.")


@router.post(
    "/admin/portal/organizations/{organization_id}/status",
    name="admin_portal_organization_status",
)
async def admin_portal_organization_status(
    request: Request, organization_id: int, db: Session = Depends(get_db)
):
    form = await request.form()
    verify_csrf(request, form)
    user = _guard(request, db)
    if isinstance(user, RedirectResponse):
        return user
    services = _portal_services()
    if services is None:
        return redirect_to("/admin/portal", msg="Base portail non configurée.")

    active = str(form.get("active", "")) == "1"
    try:
        services["admin"].set_organization_status(
            organization_id, active=active, acting_user_id=user.id
        )
    except OrganizationNotFoundError:
        return redirect_to("/admin/portal", msg="Entreprise introuvable.")
    _logger.warning(
        "portal_organization_status actor=%s organization_id=%s active=%s",
        user.username, organization_id, active,
    )
    label = "réactivée" if active else "désactivée"
    return redirect_to(f"/admin/portal/organizations/{organization_id}", msg=f"Entreprise {label}.")


# ---------------------------------------------------------------------------
# Détail entreprise — comptes + droits d'accès + audit
# ---------------------------------------------------------------------------


@router.get("/admin/portal/organizations/{organization_id}", name="admin_portal_organization_detail")
async def admin_portal_organization_detail(
    request: Request, organization_id: int, msg: str = "", db: Session = Depends(get_db)
):
    user = _guard(request, db)
    if isinstance(user, RedirectResponse):
        return user
    services = _portal_services()
    if services is None:
        return redirect_to("/admin/portal", msg="Base portail non configurée.")

    organization = services["organizations"].get_by_id(organization_id)
    if organization is None:
        return redirect_to("/admin/portal", msg="Entreprise introuvable.")

    accounts = services["accounts"].list_for_organization(organization_id)
    return render(
        request,
        "admin/portal_organization_detail.html",
        {
            "title": f"Accès clients — {organization.display_name}",
            "user": user,
            "role": user.role,
            "message": msg,
            "organization": organization,
            "accounts": accounts,
            "assets": services["asset_access"].list_for_organization(
                organization_id, active_only=False
            ),
            "audit_entries": services["audit_repo"].list_recent(
                organization_id=organization_id, account_id=None, limit=50
            ),
            "client_mappings": services["client_mappings"].list_for_organization(
                organization_id, active_only=False
            ),
            # Registre intranet ACTIF (spec Lot 2) : sélection fermée, pas de saisie libre.
            "available_clients": ClientRepository(db).active(),
            "asset_types": ASSET_TYPES,
            # Affichage UNIQUE (spec §10.1/§13) : lu puis effacé de la session,
            # UNIQUEMENT pour un compte de CETTE page (correctif Lot 6 — keyage
            # par compte, cf. _stash_temp_password).
            "temp_password": _pop_temp_password_for(request, [a.id for a in accounts]),
        },
    )


@router.post(
    "/admin/portal/organizations/{organization_id}/accounts",
    name="admin_portal_account_create",
)
async def admin_portal_account_create(
    request: Request, organization_id: int, db: Session = Depends(get_db)
):
    form = await request.form()
    verify_csrf(request, form)
    user = _guard(request, db)
    if isinstance(user, RedirectResponse):
        return user
    services = _portal_services()
    if services is None:
        return redirect_to("/admin/portal", msg="Base portail non configurée.")

    username = str(form.get("username", "")).strip()
    try:
        account, temporary_password = services["admin"].create_account(
            organization_id, username, created_by_user_id=user.id
        )
    except OrganizationNotFoundError:
        return redirect_to("/admin/portal", msg="Entreprise introuvable.")
    except UsernameInvalidError as exc:
        return redirect_to(
            f"/admin/portal/organizations/{organization_id}", msg=str(exc)
        )
    except UsernameAlreadyExistsError:
        return redirect_to(
            f"/admin/portal/organizations/{organization_id}",
            msg="Cet identifiant est déjà utilisé.",
        )
    _logger.warning(
        "portal_account_created actor=%s account=%s (id=%s) organization_id=%s",
        user.username, account.username_normalized, account.id, organization_id,
    )
    _stash_temp_password(
        request, account.id, username=account.username_normalized, password=temporary_password
    )
    return redirect_to(f"/admin/portal/organizations/{organization_id}")


@router.post(
    "/admin/portal/accounts/{account_id}/reset-password",
    name="admin_portal_account_reset_password",
)
async def admin_portal_account_reset_password(
    request: Request, account_id: int, db: Session = Depends(get_db)
):
    form = await request.form()
    verify_csrf(request, form)
    user = _guard(request, db)
    if isinstance(user, RedirectResponse):
        return user
    services = _portal_services()
    if services is None:
        return redirect_to("/admin/portal", msg="Base portail non configurée.")

    organization_id = filter_int(form.get("organization_id"))
    try:
        account, temporary_password = services["admin"].reset_password(
            account_id, acting_user_id=user.id
        )
    except AccountNotFoundError:
        return redirect_to("/admin/portal", msg="Compte introuvable.")
    _logger.warning(
        "portal_password_reset actor=%s account=%s (id=%s)",
        user.username, account.username_normalized, account.id,
    )
    _stash_temp_password(
        request, account.id, username=account.username_normalized, password=temporary_password
    )
    return redirect_to(f"/admin/portal/organizations/{organization_id or account.organization_id}")


@router.post("/admin/portal/accounts/{account_id}/status", name="admin_portal_account_status")
async def admin_portal_account_status(
    request: Request, account_id: int, db: Session = Depends(get_db)
):
    form = await request.form()
    verify_csrf(request, form)
    user = _guard(request, db)
    if isinstance(user, RedirectResponse):
        return user
    services = _portal_services()
    if services is None:
        return redirect_to("/admin/portal", msg="Base portail non configurée.")

    organization_id = filter_int(form.get("organization_id"))
    active = str(form.get("active", "")) == "1"
    try:
        services["admin"].set_account_status(account_id, active=active, acting_user_id=user.id)
    except AccountNotFoundError:
        return redirect_to("/admin/portal", msg="Compte introuvable.")
    _logger.warning(
        "portal_account_status actor=%s account_id=%s active=%s", user.username, account_id, active
    )
    label = "réactivé" if active else "désactivé"
    return redirect_to(
        f"/admin/portal/organizations/{organization_id}", msg=f"Compte {label}."
    )


# ---------------------------------------------------------------------------
# Attribution / révocation d'assets
# ---------------------------------------------------------------------------


@router.post(
    "/admin/portal/organizations/{organization_id}/assets",
    name="admin_portal_asset_grant",
)
async def admin_portal_asset_grant(
    request: Request, organization_id: int, db: Session = Depends(get_db)
):
    form = await request.form()
    verify_csrf(request, form)
    user = _guard(request, db)
    if isinstance(user, RedirectResponse):
        return user
    services = _portal_services()
    if services is None:
        return redirect_to("/admin/portal", msg="Base portail non configurée.")

    asset_type = str(form.get("asset_type", "")).strip()
    serial = normalize_serial(form.get("serial", ""))
    detail_url = f"/admin/portal/organizations/{organization_id}"
    if asset_type not in ASSET_TYPES:
        return redirect_to(detail_url, msg="Type d'asset invalide.")
    if not serial:
        return redirect_to(detail_url, msg="Numéro de série requis.")

    # A10 : existence vérifiée côté PRINCIPALE avant toute écriture portail.
    source_reference = _resolve_asset_reference(db, asset_type, serial)
    if source_reference is None:
        label = "Produit" if asset_type == ASSET_TYPE_PRODUCT else "Bundle"
        return redirect_to(detail_url, msg=f"{label} introuvable pour la série « {serial} ».")

    try:
        access = services["assets"].grant(
            organization_id,
            asset_type,
            serial,
            source_asset_reference=source_reference,
            acting_user_id=user.id,
        )
    except AssetAlreadyGrantedError as exc:
        return redirect_to(detail_url, msg=str(exc))
    except ValueError as exc:
        return redirect_to(detail_url, msg=str(exc))
    _logger.warning(
        "portal_asset_granted actor=%s organization_id=%s asset_type=%s access_id=%s",
        user.username, organization_id, asset_type, access.id,
    )
    return redirect_to(detail_url, msg=f"« {serial} » attribué.")


@router.post("/admin/portal/assets/{access_id}/revoke", name="admin_portal_asset_revoke")
async def admin_portal_asset_revoke(request: Request, access_id: int, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = _guard(request, db)
    if isinstance(user, RedirectResponse):
        return user
    services = _portal_services()
    if services is None:
        return redirect_to("/admin/portal", msg="Base portail non configurée.")

    organization_id = filter_int(form.get("organization_id"))
    detail_url = f"/admin/portal/organizations/{organization_id}"
    try:
        services["assets"].revoke(access_id, organization_id=organization_id, acting_user_id=user.id)
    except AccessNotFoundError:
        return redirect_to(detail_url, msg="Accès introuvable ou déjà révoqué.")
    _logger.warning(
        "portal_asset_revoked actor=%s organization_id=%s access_id=%s",
        user.username, organization_id, access_id,
    )
    return redirect_to(detail_url, msg="Accès révoqué.")


# ---------------------------------------------------------------------------
# Rattachement de fiches client (Lot 2 — l'auto-grant du Lot 1 pose les droits
# à la synchro miroir suivante ; cette section ne fait QUE la relation).
# ---------------------------------------------------------------------------


@router.post(
    "/admin/portal/organizations/{organization_id}/clients",
    name="admin_portal_client_mapping_create",
)
async def admin_portal_client_mapping_create(
    request: Request, organization_id: int, db: Session = Depends(get_db)
):
    form = await request.form()
    verify_csrf(request, form)
    user = _guard(request, db)
    if isinstance(user, RedirectResponse):
        return user
    services = _portal_services()
    if services is None:
        return redirect_to("/admin/portal", msg="Base portail non configurée.")

    detail_url = f"/admin/portal/organizations/{organization_id}"
    organization = services["organizations"].get_by_id(organization_id)
    if organization is None:
        return redirect_to("/admin/portal", msg="Entreprise introuvable.")

    client_name = str(form.get("client_name", "")).strip()
    if not client_name:
        return redirect_to(detail_url, msg="Fiche client requise.")
    # Sélection dans le registre ACTIF uniquement (spec Lot 2 — pas de saisie libre).
    if ClientRepository(db).by_name(client_name) is None:
        return redirect_to(detail_url, msg=f"Fiche client « {client_name} » introuvable.")

    try:
        mapping = services["client_mappings"].attach(
            organization_id, client_name, acting_user_id=user.id
        )
    except ValueError as exc:
        return redirect_to(detail_url, msg=str(exc))
    _logger.warning(
        "portal_client_mapping_created actor=%s organization_id=%s client=%s",
        user.username, organization_id, mapping.client_name,
    )
    return redirect_to(detail_url, msg=f"Fiche « {mapping.client_name} » rattachée.")


@router.post(
    "/admin/portal/clients/{mapping_id}/deactivate",
    name="admin_portal_client_mapping_deactivate",
)
async def admin_portal_client_mapping_deactivate(
    request: Request, mapping_id: int, db: Session = Depends(get_db)
):
    form = await request.form()
    verify_csrf(request, form)
    user = _guard(request, db)
    if isinstance(user, RedirectResponse):
        return user
    services = _portal_services()
    if services is None:
        return redirect_to("/admin/portal", msg="Base portail non configurée.")

    organization_id = filter_int(form.get("organization_id"))
    detail_url = f"/admin/portal/organizations/{organization_id}"
    try:
        services["client_mappings"].detach(
            mapping_id, organization_id, acting_user_id=user.id
        )
    except ClientMappingNotFoundError:
        return redirect_to(detail_url, msg="Rattachement introuvable ou déjà retiré.")
    _logger.warning(
        "portal_client_mapping_removed actor=%s organization_id=%s mapping_id=%s",
        user.username, organization_id, mapping_id,
    )
    return redirect_to(detail_url, msg="Rattachement retiré.")
