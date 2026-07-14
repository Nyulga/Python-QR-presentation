"""Services applicatifs du portail client — tests unitaires sur doubles en mémoire.

Aucune base, aucun framework : les fakes implémentent les ports du domaine en
MIROIR EXACT des sémantiques SQL (notamment ``set_password`` qui incrémente
``session_version`` — pilier de l'invalidation globale des sessions — et la
dénormalisation du statut d'entreprise dans les lectures de comptes).

Couverture (spec §15) : authentification (réponses génériques, anti-énumération
temporelle, verrouillage), sessions (expiration absolue/inactivité/rotation/
version), autorisation d'assets (isolation inter-entreprises, refus par
défaut), administration (mot de passe temporaire, désactivations) et contrat
best-effort de l'audit.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from types import SimpleNamespace

import pytest

from app.application.portal.administration import PortalAccountAdministrationService
from app.application.portal.asset_access import PortalAssetAccessService
from app.application.portal.audit import PortalAuditService
from app.application.portal.authentication import PortalAuthenticationService
from app.application.portal.sessions import PortalSessionService
from app.domain.portal.entities import (
    AuthenticationOutcome,
    PasswordChangeOutcome,
)
from app.domain.portal.errors import (
    AccessNotFoundError,
    AssetAlreadyGrantedError,
    OrganizationNotFoundError,
    UsernameAlreadyExistsError,
    UsernameInvalidError,
)
from app.domain.portal.rules import EVENT_PASSWORD_CHANGE
from portal_fakes import (
    ExplodingAuditRepository,
    FakeAccountRepository,
    FakeAssetAccessRepository,
    FakeAuditRepository,
    FakeOrganizationRepository,
    FakeSessionRepository,
    MutableClock,
    fake_hash,
)

# Doubles en mémoire : partagés avec les tests HTTP — voir tests/portal_fakes.py.


# ---------------------------------------------------------------------------
# Environnement de test câblé
# ---------------------------------------------------------------------------

PASSWORD = "Secret-1234!"


def make_env(*, audit_repo=None, inactivity_seconds=1800, absolute_seconds=28800):
    clock = MutableClock(datetime(2026, 7, 10, 12, 0, 0))
    organizations = FakeOrganizationRepository()
    accounts = FakeAccountRepository(organizations)
    sessions_repo = FakeSessionRepository()
    access_repo = FakeAssetAccessRepository()
    audit_repo = audit_repo if audit_repo is not None else FakeAuditRepository()
    audit = PortalAuditService(audit_repo, clock=clock.now)
    verify_calls: list[tuple[str, str | None]] = []

    def fake_verify(password: str, stored: str | None) -> bool:
        verify_calls.append((password, stored))  # trace : TOUJOURS appelé (A21)
        return stored is not None and stored == fake_hash(password)

    return SimpleNamespace(
        clock=clock,
        organizations=organizations,
        accounts=accounts,
        sessions_repo=sessions_repo,
        access_repo=access_repo,
        audit_repo=audit_repo,
        verify_calls=verify_calls,
        auth=PortalAuthenticationService(
            accounts,
            audit,
            verify_password=fake_verify,
            hash_password_func=fake_hash,
            clock=clock.now,
        ),
        sessions=PortalSessionService(
            sessions_repo,
            accounts,
            audit,
            inactivity_seconds=inactivity_seconds,
            absolute_seconds=absolute_seconds,
            clock=clock.now,
        ),
        assets=PortalAssetAccessService(access_repo, audit, clock=clock.now),
        admin=PortalAccountAdministrationService(
            organizations,
            accounts,
            sessions_repo,
            audit,
            hash_password_func=fake_hash,
            clock=clock.now,
        ),
    )


def seed_account(env, username="usap", *, force_change=False, org=None):
    organization = org or env.admin.create_organization("USAP")
    account = env.accounts.create(
        organization_id=organization.id,
        username_normalized=username,
        password_hash=fake_hash(PASSWORD),
        force_password_change=force_change,
    )
    return organization, account


def audit_events(env, event_type):
    return [event for event in env.audit_repo.events if event.event_type == event_type]


# ---------------------------------------------------------------------------
# Authentification
# ---------------------------------------------------------------------------


def test_authenticate_succes_et_remise_a_zero_du_compteur():
    env = make_env()
    _, account = seed_account(env)
    env.accounts.rows[account.id]["failed_login_count"] = 3

    result = env.auth.authenticate("  USAP  ", PASSWORD)

    assert result.is_success and result.account is not None
    assert result.must_change_password is False
    row = env.accounts.rows[account.id]
    assert row["failed_login_count"] == 0
    assert row["last_login_at"] == env.clock.value
    assert audit_events(env, "login")[-1].outcome == "success"


def test_authenticate_mauvais_mot_de_passe_generique_et_compte():
    env = make_env()
    seed_account(env)

    result = env.auth.authenticate("usap", "Mauvais-9999!")

    assert result.outcome is AuthenticationOutcome.INVALID_CREDENTIALS
    assert result.account is None
    event = audit_events(env, "login")[-1]
    assert event.outcome == "denied" and event.metadata["reason"] == "bad_password"


def test_authenticate_compte_inconnu_meme_issue_et_verify_appele():
    env = make_env()

    result = env.auth.authenticate("fantome", "Peu-Importe-1!")

    # Issue générique STRICTEMENT identique au mauvais mot de passe.
    assert result.outcome is AuthenticationOutcome.INVALID_CREDENTIALS
    assert result.account is None
    assert audit_events(env, "login")[-1].metadata["reason"] == "unknown_account"
    # Anti-énumération temporelle : verify a bien été appelé avec stored=None
    # (coût de calcul comparable à un vrai compte — hash factice, audit A21).
    assert any(stored is None for _, stored in env.verify_calls)


def test_authenticate_compte_desactive_refus_interne_disabled():
    env = make_env()
    _, account = seed_account(env)
    env.accounts.rows[account.id]["status"] = "disabled"

    result = env.auth.authenticate("usap", PASSWORD)

    assert result.outcome is AuthenticationOutcome.DISABLED
    assert audit_events(env, "login")[-1].metadata["reason"] == "account_disabled"


def test_authenticate_entreprise_desactivee_refusee():
    env = make_env()
    organization, _ = seed_account(env)
    env.organizations.set_status(organization.id, "disabled")

    result = env.auth.authenticate("usap", PASSWORD)

    assert result.outcome is AuthenticationOutcome.DISABLED
    assert audit_events(env, "login")[-1].metadata["reason"] == "organization_disabled"


def test_authenticate_verrouillage_apres_5_echecs_meme_bon_mot_de_passe():
    env = make_env()
    _, account = seed_account(env)

    for _ in range(5):
        env.auth.authenticate("usap", "Faux-Mdp-999!")
    row = env.accounts.rows[account.id]
    assert row["failed_login_count"] == 5 and row["locked_until"] is not None

    # Pendant le verrou, MÊME le bon mot de passe est refusé, sans incrément.
    result = env.auth.authenticate("usap", PASSWORD)
    assert result.outcome is AuthenticationOutcome.LOCKED
    assert env.accounts.rows[account.id]["failed_login_count"] == 5


def test_authenticate_verrou_expire_puis_succes():
    env = make_env()
    seed_account(env)
    for _ in range(5):
        env.auth.authenticate("usap", "Faux-Mdp-999!")

    env.clock.advance(minutes=16)  # verrou de 15 min expiré

    assert env.auth.authenticate("usap", PASSWORD).is_success


def test_authenticate_force_password_change_remonte():
    env = make_env()
    seed_account(env, force_change=True)

    result = env.auth.authenticate("usap", PASSWORD)

    assert result.is_success and result.must_change_password is True


def test_change_password_mauvais_actuel_refus_generique():
    env = make_env()
    _, account = seed_account(env)

    result = env.auth.change_password(account.id, "Faux-Actuel-1!", "Nouveau-5678?!")

    assert result.outcome is PasswordChangeOutcome.INVALID_CURRENT
    assert audit_events(env, EVENT_PASSWORD_CHANGE)[-1].outcome == "denied"


def test_change_password_faible_griefs_sans_audit():
    env = make_env()
    _, account = seed_account(env)

    result = env.auth.change_password(account.id, PASSWORD, "court")

    assert result.outcome is PasswordChangeOutcome.WEAK_PASSWORD
    assert result.policy_errors  # griefs de politique remontés à l'UI
    assert audit_events(env, EVENT_PASSWORD_CHANGE) == []  # aucun signal sécurité


def test_change_password_identique_a_l_actuel_refuse():
    env = make_env()
    _, account = seed_account(env)

    result = env.auth.change_password(account.id, PASSWORD, PASSWORD)

    assert result.outcome is PasswordChangeOutcome.WEAK_PASSWORD


def test_change_password_succes_bump_version_et_flag():
    env = make_env()
    _, account = seed_account(env, force_change=True)

    result = env.auth.change_password(account.id, PASSWORD, "Nouveau-5678?!")

    assert result.is_success
    row = env.accounts.rows[account.id]
    assert row["password_hash"] == fake_hash("Nouveau-5678?!")
    assert row["session_version"] == 2  # invalidation globale
    assert row["force_password_change"] is False
    assert audit_events(env, EVENT_PASSWORD_CHANGE)[-1].outcome == "success"


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------


def test_session_ouverture_validation_et_glissement_inactivite():
    env = make_env()
    _, account = seed_account(env)
    token = env.sessions.open_session(account.id)
    assert token

    context = env.sessions.validate(token)
    assert context is not None and context.account.id == account.id

    # Fenêtre GLISSANTE : 20 min + validation (touch) + 20 min → toujours valide
    # (40 min au total > 30 min, mais jamais 30 min SANS activité).
    env.clock.advance(minutes=20)
    assert env.sessions.validate(token) is not None
    env.clock.advance(minutes=20)
    assert env.sessions.validate(token) is not None


def test_session_inactivite_30_min_revoquee():
    env = make_env()
    _, account = seed_account(env)
    token = env.sessions.open_session(account.id)

    env.clock.advance(minutes=31)

    assert env.sessions.validate(token) is None
    # Revalidation immédiate : toujours None (révoquée au passage).
    assert env.sessions.validate(token) is None


def test_session_expiration_absolue_meme_active():
    # Inactivité énorme pour isoler la borne ABSOLUE (1 h ici).
    env = make_env(inactivity_seconds=10**6, absolute_seconds=3600)
    _, account = seed_account(env)
    token = env.sessions.open_session(account.id)

    env.clock.advance(minutes=61)

    assert env.sessions.validate(token) is None


def test_session_token_inconnu_ou_vide():
    env = make_env()
    assert env.sessions.validate("jamais-emis") is None
    assert env.sessions.validate("") is None
    assert env.sessions.validate(None) is None


def test_session_close_revoque_et_audite():
    env = make_env()
    _, account = seed_account(env)
    token = env.sessions.open_session(account.id)

    assert env.sessions.close(token) is True
    assert env.sessions.validate(token) is None
    assert env.sessions.close(token) is False  # déjà close
    assert audit_events(env, "logout")[-1].outcome == "success"


def test_session_invalidee_par_changement_de_mot_de_passe():
    env = make_env()
    _, account = seed_account(env)
    token = env.sessions.open_session(account.id)

    env.auth.change_password(account.id, PASSWORD, "Nouveau-5678?!")

    # session_version du compte a bougé : l'ancienne session meurt SANS avoir
    # été explicitement révoquée (c'est le pilier de l'invalidation globale).
    assert env.sessions.validate(token) is None


def test_session_rotation_apres_changement_mot_de_passe():
    env = make_env()
    _, account = seed_account(env)
    old_token = env.sessions.open_session(account.id)
    env.auth.change_password(account.id, PASSWORD, "Nouveau-5678?!")

    new_token = env.sessions.rotate(old_token, account.id)

    assert new_token and new_token != old_token
    assert env.sessions.validate(old_token) is None
    context = env.sessions.validate(new_token)
    assert context is not None and context.session.session_version == 2


def test_session_compte_desactive_refusee_et_ouverture_impossible():
    env = make_env()
    _, account = seed_account(env)
    token = env.sessions.open_session(account.id)

    env.accounts.set_status(account.id, "disabled", bump_session_version=True)

    assert env.sessions.validate(token) is None
    assert env.sessions.open_session(account.id) is None


def test_session_entreprise_desactivee_refusee():
    env = make_env()
    organization, account = seed_account(env)
    token = env.sessions.open_session(account.id)

    env.organizations.set_status(organization.id, "disabled")

    assert env.sessions.validate(token) is None


def test_session_purge_expirees_et_revoquees():
    env = make_env()
    _, account = seed_account(env)
    token_a = env.sessions.open_session(account.id)
    env.sessions.open_session(account.id)
    env.sessions.close(token_a)  # une révoquée, une vivante

    assert env.sessions.purge_expired() == 1  # la révoquée part
    env.clock.advance(hours=9)  # la vivante dépasse la borne absolue
    assert env.sessions.purge_expired() == 1


# ---------------------------------------------------------------------------
# Autorisation d'assets
# ---------------------------------------------------------------------------


def seed_two_orgs_with_assets(env):
    org_a = env.admin.create_organization("USAP")
    org_b = env.admin.create_organization("AUTRE")
    access_a = env.assets.grant(org_a.id, "product", "MUZA-000189")
    access_b = env.assets.grant(org_b.id, "product", "MUZA-000200")
    return org_a, org_b, access_a, access_b


def test_resolve_serial_normalise_et_trouve_le_sien():
    env = make_env()
    org_a, _, access_a, _ = seed_two_orgs_with_assets(env)

    found = env.assets.resolve_serial(org_a.id, "  muza-000189  ")

    assert found is not None and found.portal_asset_id == access_a.portal_asset_id


def test_resolve_serial_asset_d_une_autre_entreprise_refus_muet():
    env = make_env()
    org_a, _, _, _ = seed_two_orgs_with_assets(env)

    assert env.assets.resolve_serial(org_a.id, "MUZA-000200") is None
    event = audit_events(env, "search")[-1]
    assert event.outcome == "denied"
    # La série COMPLÈTE ne doit jamais fuiter dans l'audit d'un échec.
    assert event.metadata["serial_masked"] == "MU***00"
    assert "MUZA-000200" not in str(event.metadata)


def test_resolve_serial_inexistante_ou_revoquee_meme_reponse():
    env = make_env()
    org_a, _, access_a, _ = seed_two_orgs_with_assets(env)

    assert env.assets.resolve_serial(org_a.id, "INCONNUE-1") is None
    env.assets.revoke(access_a.id, organization_id=org_a.id)
    assert env.assets.resolve_serial(org_a.id, "MUZA-000189") is None
    assert env.assets.resolve_serial(org_a.id, "") is None


def test_authorize_view_isolation_stricte_entre_entreprises():
    env = make_env()
    org_a, org_b, access_a, access_b = seed_two_orgs_with_assets(env)

    assert env.assets.authorize_view(org_a.id, access_a.portal_asset_id) is not None
    # L'identifiant opaque d'une AUTRE entreprise : refus sans fuite.
    assert env.assets.authorize_view(org_a.id, access_b.portal_asset_id) is None
    assert env.assets.authorize_view(org_a.id, "00000000-0000-4000-8000-000000000000") is None
    env.assets.revoke(access_a.id, organization_id=org_a.id)
    assert env.assets.authorize_view(org_a.id, access_a.portal_asset_id) is None


def test_grant_idempotent_pour_la_meme_entreprise():
    env = make_env()
    org_a, _, access_a, _ = seed_two_orgs_with_assets(env)

    again = env.assets.grant(org_a.id, "product", "MUZA-000189")

    assert again.id == access_a.id
    assert len(env.access_repo.rows) == 2  # aucun doublon créé


def test_grant_refuse_si_deja_attribue_a_une_autre_entreprise():
    env = make_env()
    _, org_b, _, _ = seed_two_orgs_with_assets(env)

    with pytest.raises(AssetAlreadyGrantedError):
        env.assets.grant(org_b.id, "product", "MUZA-000189")


def test_grant_apres_revocation_reactive_avec_le_meme_identifiant():
    env = make_env()
    org_a, org_b, access_a, _ = seed_two_orgs_with_assets(env)
    env.assets.revoke(access_a.id, organization_id=org_a.id)

    # L'autre entreprise peut désormais recevoir la série (plus d'actif ailleurs).
    granted_b = env.assets.grant(org_b.id, "product", "MUZA-000189")
    assert granted_b.organization_id == org_b.id

    # Et la ré-attribution à A réactive SA ligne historique (même portal_asset_id)…
    env.assets.revoke(granted_b.id, organization_id=org_b.id)
    regranted_a = env.assets.grant(org_a.id, "product", "MUZA-000189")
    assert regranted_a.portal_asset_id == access_a.portal_asset_id


def test_grant_valide_type_et_serie():
    env = make_env()
    org = env.admin.create_organization("USAP")
    with pytest.raises(ValueError):
        env.assets.grant(org.id, "gadget", "MUZA-1")
    with pytest.raises(ValueError):
        env.assets.grant(org.id, "product", "   ")


def test_revoke_inconnu_ou_deja_revoque_leve():
    env = make_env()
    org_a, _, access_a, _ = seed_two_orgs_with_assets(env)
    env.assets.revoke(access_a.id, organization_id=org_a.id)

    with pytest.raises(AccessNotFoundError):
        env.assets.revoke(access_a.id, organization_id=org_a.id)
    with pytest.raises(AccessNotFoundError):
        env.assets.revoke(9999, organization_id=org_a.id)


# ---------------------------------------------------------------------------
# Administration
# ---------------------------------------------------------------------------


def test_create_organization_et_nom_obligatoire():
    env = make_env()
    organization = env.admin.create_organization("  USAP  ")
    assert organization.status == "active" and organization.display_name == "USAP"
    assert len(organization.public_key) == 36
    with pytest.raises(ValueError):
        env.admin.create_organization("   ")


def test_create_account_temporaire_conforme_et_force_change():
    env = make_env()
    organization = env.admin.create_organization("USAP")

    account, temporary = env.admin.create_account(organization.id, "  Client-01  ")

    assert account.username_normalized == "client-01"
    assert account.force_password_change is True
    from app.core.security import validate_password_strength

    assert validate_password_strength(temporary) == []
    # Le temporaire n'apparaît dans AUCUN événement d'audit.
    assert all(temporary not in str(event.metadata) for event in env.audit_repo.events)


def test_create_account_refuse_doublon_invalide_et_org_inconnue():
    env = make_env()
    organization = env.admin.create_organization("USAP")
    env.admin.create_account(organization.id, "usap")

    with pytest.raises(UsernameAlreadyExistsError):
        env.admin.create_account(organization.id, "USAP")  # même normalisé
    with pytest.raises(UsernameInvalidError):
        env.admin.create_account(organization.id, "a b")
    with pytest.raises(OrganizationNotFoundError):
        env.admin.create_account(9999, "nouveau")


def test_reset_password_invalide_les_sessions_et_force_le_changement():
    env = make_env()
    _, account = seed_account(env)
    token = env.sessions.open_session(account.id)

    refreshed, temporary = env.admin.reset_password(account.id)

    assert refreshed.force_password_change is True
    assert refreshed.session_version == 2
    assert env.sessions.validate(token) is None
    # Le client peut se connecter avec le temporaire… et doit le changer.
    result = env.auth.authenticate("usap", temporary)
    assert result.is_success and result.must_change_password is True


def test_disable_account_coupe_sessions_et_connexion_puis_reactivation():
    env = make_env()
    _, account = seed_account(env)
    token = env.sessions.open_session(account.id)

    env.admin.set_account_status(account.id, active=False)
    assert env.sessions.validate(token) is None
    assert env.auth.authenticate("usap", PASSWORD).outcome is AuthenticationOutcome.DISABLED

    env.admin.set_account_status(account.id, active=True)
    assert env.auth.authenticate("usap", PASSWORD).is_success


def test_disable_organization_coupe_tout():
    env = make_env()
    organization, account = seed_account(env)
    token = env.sessions.open_session(account.id)

    env.admin.set_organization_status(organization.id, active=False)

    assert env.sessions.validate(token) is None
    assert env.auth.authenticate("usap", PASSWORD).outcome is AuthenticationOutcome.DISABLED
    with pytest.raises(OrganizationNotFoundError):
        env.admin.set_organization_status(9999, active=False)


# ---------------------------------------------------------------------------
# Audit best-effort
# ---------------------------------------------------------------------------


def test_audit_en_panne_ne_bloque_jamais_le_flux():
    env = make_env(audit_repo=ExplodingAuditRepository())
    _, account = seed_account(env)

    result = env.auth.authenticate("usap", PASSWORD)  # ne doit PAS lever
    assert result.is_success

    token = env.sessions.open_session(account.id)
    assert env.sessions.validate(token) is not None
    assert env.sessions.close(token) is True  # logout audité en panne : avalé


def test_entites_gelees_non_mutables():
    """Les entités du domaine sont immuables (dataclasses frozen)."""
    env = make_env()
    _, account = seed_account(env)
    with pytest.raises(AttributeError):
        account.status = "disabled"  # type: ignore[misc]
    clone = replace(account, status="disabled")
    assert clone.status == "disabled" and account.status == "active"
