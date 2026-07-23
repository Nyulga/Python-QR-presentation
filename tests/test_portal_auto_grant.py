"""Service d'auto-grant portail — tests unitaires sur doubles en mémoire.

Aucune base, aucun framework : les fakes implémentent les ports en MIROIR de la
sémantique SQL (notamment ``grant_from_sync`` — additif, ne réactive jamais un
révoqué — et le JOIN de statut d'entreprise de ``list_active_normalized``). Les
tests d'intégration MariaDB (``test_portal_auto_grant_integration``) prouvent ces
sémantiques côté SQL ; ceux-ci verrouillent la LOGIQUE de correspondance.

Le normaliseur de noms client injecté est le MÊME que la production
(``ClientRepository.normalize``) : casse + espaces (l'import direct est permis
ici, ce n'est pas un fichier du paquet portail scanné par le garde-fou).
"""

from __future__ import annotations

from datetime import datetime

from app.application.portal.audit import PortalAuditService
from app.application.portal.auto_grant import AutoGrantSummary, PortalAutoGrantService
from app.domain.portal.rules import (
    EVENT_ASSET_AUTO_GRANT_AMBIGUOUS,
    EVENT_ASSET_AUTO_GRANTED,
)
from app.domain.repositories.client import ClientRepository
from portal_fakes import (
    FakeAssetAccessRepository,
    FakeAuditRepository,
    FakeOrganizationClientRepository,
    FakeOrganizationRepository,
    MutableClock,
)

NOW = datetime(2026, 7, 21, 9, 0, 0)


def _serial(raw: object) -> str:
    """Normaliseur de série de test (comme app.core.security.normalize_serial :
    trim + majuscules) — évite de dépendre de l'implémentation exacte ici."""
    return str(raw or "").strip().upper()


class _Ids:
    """Générateur d'identifiants opaques déterministe (audit/tests lisibles)."""

    def __init__(self) -> None:
        self.n = 0

    def __call__(self) -> str:
        self.n += 1
        return f"pid-{self.n:04d}"


def _wire():
    orgs = FakeOrganizationRepository()
    mappings = FakeOrganizationClientRepository(orgs)
    access = FakeAssetAccessRepository()
    audit_repo = FakeAuditRepository()
    service = PortalAutoGrantService(
        mappings,
        access,
        PortalAuditService(audit_repo, clock=MutableClock(NOW).now),
        normalize_client=ClientRepository.normalize,
        normalize_serial=_serial,
        clock=MutableClock(NOW).now,
        generate_id=_Ids(),
    )
    return service, orgs, mappings, access, audit_repo


def test_no_op_quand_aucun_rattachement():
    service, *_ = _wire()
    summary = service.grant_for_published(
        [("Kaiser", "AA-1")], sync_reference="run-1"
    )
    assert summary == AutoGrantSummary()


def test_pose_le_droit_pour_un_client_rattache_et_audite():
    service, orgs, mappings, access, audit_repo = _wire()
    org = orgs.create(public_key="k1", display_name="Kaiser SA", created_by_user_id=1)
    mappings.add(
        organization_id=org.id,
        client_name="Kaiser",
        client_name_normalized=ClientRepository.normalize("Kaiser"),
    )

    summary = service.grant_for_published(
        [("Kaiser", "MUZA-000189"), ("Autre", "ZZ-9")], sync_reference="run-1"
    )

    assert summary.granted == 1
    assert summary.per_organization == {org.id: 1}
    posed = access.find_active_for_org_by_serial(org.id, "MUZA-000189")
    assert posed is not None
    assert posed.source_sync_reference == "run-1"
    # Audit : événement dédié, série MASQUÉE (jamais en clair).
    assert len(audit_repo.events) == 1
    event = audit_repo.events[0]
    assert event.event_type == EVENT_ASSET_AUTO_GRANTED
    assert event.organization_id == org.id
    assert event.metadata["serial_masked"] == "MU***89"
    assert "MUZA-000189" not in str(event.metadata)


def test_normalisation_casse_et_espaces_du_nom_client():
    """« KAISER » (avec espace/casse) côté produit matche le rattachement « Kaiser »."""
    service, orgs, mappings, access, _ = _wire()
    org = orgs.create(public_key="k1", display_name="Kaiser SA", created_by_user_id=1)
    mappings.add(
        organization_id=org.id,
        client_name="Kaiser",
        client_name_normalized=ClientRepository.normalize("Kaiser"),
    )

    summary = service.grant_for_published(
        [("  KAISER ", "AA-1")], sync_reference="run-1"
    )

    assert summary.granted == 1
    assert access.find_active_for_org_by_serial(org.id, "AA-1") is not None


def test_correspondance_multi_noms_pour_une_entreprise():
    """Deux orthographes rattachées à la même entreprise : les deux matchent."""
    service, orgs, mappings, access, _ = _wire()
    org = orgs.create(public_key="k1", display_name="Kaiser SA", created_by_user_id=1)
    for name in ("Kaiser", "Kaiser Industrie"):
        mappings.add(
            organization_id=org.id,
            client_name=name,
            client_name_normalized=ClientRepository.normalize(name),
        )

    summary = service.grant_for_published(
        [("Kaiser", "AA-1"), ("kaiser industrie", "BB-2")], sync_reference="run-1"
    )

    assert summary.granted == 2
    assert access.count_active_for_organization(org.id) == 2


def test_client_ambigu_bloque_aucun_droit_et_audite():
    """Nom rattaché à ≥ 2 entreprises actives (P0-1) → AUCUN droit posé + alerte.

    Décision PO : un rattachement ambigu bloque tout nouvel auto-grant pour ce
    client (aucune entreprise, aucune série) ; l'admin tranche ensuite à la
    main. Bilan ``ambiguous`` exploitable + audit 1× par client (pas par série)."""
    service, orgs, mappings, access, audit_repo = _wire()
    org_a = orgs.create(public_key="a", display_name="A", created_by_user_id=1)
    org_b = orgs.create(public_key="b", display_name="B", created_by_user_id=1)
    for org in (org_a, org_b):
        mappings.add(
            organization_id=org.id,
            client_name="Kaiser",
            client_name_normalized=ClientRepository.normalize("Kaiser"),
        )

    summary = service.grant_for_published(
        [("Kaiser", "AA-1"), ("Kaiser", "BB-2")], sync_reference="run-1"
    )

    # Aucun droit posé nulle part.
    assert summary.granted == 0
    assert summary.per_organization == {}
    assert access.count_active_for_organization(org_a.id) == 0
    assert access.count_active_for_organization(org_b.id) == 0
    # Bilan d'ambiguïté exploitable par la composition (ids triés, 2 séries).
    key = ClientRepository.normalize("Kaiser")
    assert summary.ambiguous == {key: (org_a.id, org_b.id)}
    assert summary.ambiguous_serials_skipped == {key: 2}
    # Audit : 1 seul événement (par client, pas par série), série JAMAIS en clair.
    assert len(audit_repo.events) == 1
    event = audit_repo.events[0]
    assert event.event_type == EVENT_ASSET_AUTO_GRANT_AMBIGUOUS
    assert event.metadata["organizations"] == [org_a.id, org_b.id]
    assert event.metadata["serials_skipped"] == 2
    assert "AA-1" not in str(event.metadata) and "BB-2" not in str(event.metadata)


def test_ambigu_et_mono_entreprise_dans_le_meme_run():
    """Un client ambigu bloqué n'empêche PAS un client mono-entreprise d'être posé."""
    service, orgs, mappings, access, audit_repo = _wire()
    solo = orgs.create(public_key="s", display_name="Solo", created_by_user_id=1)
    mappings.add(
        organization_id=solo.id,
        client_name="Bosch",
        client_name_normalized=ClientRepository.normalize("Bosch"),
    )
    org_a = orgs.create(public_key="a", display_name="A", created_by_user_id=1)
    org_b = orgs.create(public_key="b", display_name="B", created_by_user_id=1)
    for org in (org_a, org_b):
        mappings.add(
            organization_id=org.id,
            client_name="Kaiser",
            client_name_normalized=ClientRepository.normalize("Kaiser"),
        )

    summary = service.grant_for_published(
        [("Bosch", "S1"), ("Kaiser", "K1")], sync_reference="run-1"
    )

    # Le mono-entreprise est posé normalement, l'ambigu est bloqué.
    assert summary.granted == 1
    assert summary.per_organization == {solo.id: 1}
    assert access.find_active_for_org_by_serial(solo.id, "S1") is not None
    key = ClientRepository.normalize("Kaiser")
    assert summary.ambiguous == {key: (org_a.id, org_b.id)}
    assert summary.ambiguous_serials_skipped == {key: 1}
    # 1 audit auto_granted (Bosch) + 1 audit ambiguous (Kaiser).
    types = sorted(e.event_type for e in audit_repo.events)
    assert types == sorted([EVENT_ASSET_AUTO_GRANTED, EVENT_ASSET_AUTO_GRANT_AMBIGUOUS])


def test_ambiguite_uniquement_sur_entreprises_actives():
    """Une 2e entreprise DÉSACTIVÉE ne rend PAS le client ambigu : droit posé."""
    service, orgs, mappings, access, _ = _wire()
    org_on = orgs.create(public_key="on", display_name="Active", created_by_user_id=1)
    org_off = orgs.create(public_key="off", display_name="Off", created_by_user_id=1)
    for org in (org_on, org_off):
        mappings.add(
            organization_id=org.id,
            client_name="Kaiser",
            client_name_normalized=ClientRepository.normalize("Kaiser"),
        )
    orgs.set_status(org_off.id, "disabled")  # ne compte plus dans l'ambiguïté

    summary = service.grant_for_published([("Kaiser", "AA-1")], sync_reference="run-1")

    # Une seule entreprise active → cas nominal, aucun blocage.
    assert summary.granted == 1
    assert summary.per_organization == {org_on.id: 1}
    assert summary.ambiguous == {}
    assert access.find_active_for_org_by_serial(org_on.id, "AA-1") is not None
    assert access.count_active_for_organization(org_off.id) == 0


def test_entreprise_inactive_ignoree():
    service, orgs, mappings, access, _ = _wire()
    org = orgs.create(public_key="k", display_name="Kaiser", created_by_user_id=1)
    mappings.add(
        organization_id=org.id,
        client_name="Kaiser",
        client_name_normalized=ClientRepository.normalize("Kaiser"),
    )
    orgs.set_status(org.id, "disabled")

    summary = service.grant_for_published([("Kaiser", "AA-1")], sync_reference="run-1")

    assert summary == AutoGrantSummary()
    assert access.count_active_for_organization(org.id) == 0


def test_rattachement_inactif_ignore():
    service, orgs, mappings, access, _ = _wire()
    org = orgs.create(public_key="k", display_name="Kaiser", created_by_user_id=1)
    row = mappings.add(
        organization_id=org.id,
        client_name="Kaiser",
        client_name_normalized=ClientRepository.normalize("Kaiser"),
    )
    assert mappings.deactivate(row.id, organization_id=org.id) is True

    summary = service.grant_for_published([("Kaiser", "AA-1")], sync_reference="run-1")

    assert summary == AutoGrantSummary()


def test_idempotence_deux_passages():
    """Rejouer la synchro ne pose aucun doublon (grant_from_sync = None si actif)."""
    service, orgs, mappings, access, audit_repo = _wire()
    org = orgs.create(public_key="k", display_name="Kaiser", created_by_user_id=1)
    mappings.add(
        organization_id=org.id,
        client_name="Kaiser",
        client_name_normalized=ClientRepository.normalize("Kaiser"),
    )

    first = service.grant_for_published([("Kaiser", "AA-1")], sync_reference="run-1")
    second = service.grant_for_published([("Kaiser", "AA-1")], sync_reference="run-2")

    assert first.granted == 1
    assert second.granted == 0  # rien de neuf
    assert access.count_active_for_organization(org.id) == 1
    assert len(audit_repo.events) == 1  # pas de second audit


def test_wiring_no_op_si_synchro_non_reussie_ou_rien_publie():
    """Gardes du câblage intranet : court-circuit AVANT tout accès à la base
    portail quand la synchro n'a pas réussi ou n'a rien publié (pas de Docker)."""
    from app.application.settings.portal_auto_grant import apply_auto_grant_after_mirror_sync

    assert apply_auto_grant_after_mirror_sync({"status": "error"}) == 0
    assert apply_auto_grant_after_mirror_sync({"status": "skipped"}) == 0
    assert (
        apply_auto_grant_after_mirror_sync({"status": "ok", "published_products": []}) == 0
    )
    assert apply_auto_grant_after_mirror_sync({"status": "ok"}) == 0


def test_wiring_emet_une_alerte_portail_par_client_ambigu(monkeypatch):
    """Composition intranet : UN ``record_system_event`` 'portal'/'warning' par
    client ambigu (dedup_key = clé client) ; le décompte de droits posés reste
    le ``granted`` du bilan (0 ici, tout étant bloqué)."""
    import app.application.settings.portal_auto_grant as comp

    calls: list[tuple] = []
    monkeypatch.setattr(comp, "record_system_event", lambda *a, **k: calls.append((a, k)))
    monkeypatch.setattr(comp, "portal_engine", lambda: object())

    class _FakeService:
        def __init__(self, *a, **k):
            pass

        def grant_for_published(self, pairs, *, sync_reference):
            return AutoGrantSummary(
                granted=0,
                ambiguous={"kaiser": (1, 2), "acme": (3, 4)},
                ambiguous_serials_skipped={"kaiser": 2, "acme": 1},
            )

    monkeypatch.setattr(comp, "PortalAutoGrantService", _FakeService)

    posed = comp.apply_auto_grant_after_mirror_sync(
        {"status": "ok", "published_products": [{"client": "Kaiser", "serial": "S1"}]}
    )

    assert posed == 0
    assert len(calls) == 2  # une alerte par client ambigu
    for args, kwargs in calls:
        assert args[0] == "portal"
        assert kwargs["severity"] == "warning"
        assert kwargs["dedup_key"] == kwargs["metadata"]["client"]
    assert sorted(k["dedup_key"] for _, k in calls) == ["acme", "kaiser"]


def test_wiring_aucune_alerte_portail_si_pas_d_ambiguite(monkeypatch):
    """Cas nominal : aucun événement 'portal' émis quand ``ambiguous`` est vide."""
    import app.application.settings.portal_auto_grant as comp

    calls: list[tuple] = []
    monkeypatch.setattr(comp, "record_system_event", lambda *a, **k: calls.append((a, k)))
    monkeypatch.setattr(comp, "portal_engine", lambda: object())

    class _FakeService:
        def __init__(self, *a, **k):
            pass

        def grant_for_published(self, pairs, *, sync_reference):
            return AutoGrantSummary(granted=1, per_organization={1: 1})

    monkeypatch.setattr(comp, "PortalAutoGrantService", _FakeService)

    posed = comp.apply_auto_grant_after_mirror_sync(
        {"status": "ok", "published_products": [{"client": "Kaiser", "serial": "S1"}]}
    )

    assert posed == 1
    categories = [args[0] for args, _ in calls]
    assert "portal" not in categories
    assert categories == ["system"]  # seul le bilan info habituel


def test_produit_sans_client_ou_serie_vide_ignore():
    service, orgs, mappings, access, _ = _wire()
    org = orgs.create(public_key="k", display_name="Kaiser", created_by_user_id=1)
    mappings.add(
        organization_id=org.id,
        client_name="Kaiser",
        client_name_normalized=ClientRepository.normalize("Kaiser"),
    )

    summary = service.grant_for_published(
        [("", "AA-1"), ("Kaiser", ""), ("   ", "BB-2")], sync_reference="run-1"
    )

    assert summary == AutoGrantSummary()
