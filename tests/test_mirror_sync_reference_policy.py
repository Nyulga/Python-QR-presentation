"""Gouvernance de publication PAR RÉFÉRENCE — sync produit + plaque (lot P2).

Tests d'intégration MariaDB (brief P2) sur le chemin miroir RÉEL
(``MirrorSyncService.run``) :

- REF-1 : deux références, politiques de champs différentes → chaque payload
  miroir suit SA politique.
- REF-2 : champ publié → repassé interne → re-sync → valeur ABSENTE du miroir
  (le DELETE+INSERT de ``_replace_rows`` fait le travail — prouvé ici).
- REF-3 : plaque — ligne ``field`` autorisée par A, interdite par B.
- REF-4 : plaque — lignes ``specs`` gouvernées par le pseudo-champ
  ``nameplate_specs`` de chaque référence.
- REF-5 : même champ personnalisé, politiques différentes → aucune fuite croisée.
- §9 : ligne ``field`` obligatoire interdite par la référence → alerte système
  nommant le code référence et le champ, valeur JAMAIS publiée.
- §18 : produit sans référence → publication minimale sûre + événement système
  (jamais de repli sur la config globale).
- PORTAL-1 (§22) : la vue publique/portail (même lecteur ``public_mirror``)
  d'un produit dont la référence interdit un champ ne contient pas la valeur.

Réutilise la fixture ``sync_env`` et les aides de
``test_mirror_sync_run_integration`` (mêmes tables, même DDL miroir de
baseline) — fichier séparé pour rester hors de la zone bundle du lot P3.
"""

from __future__ import annotations

import json

import pytest

# Aides partagées ; la fixture ``sync_env`` est fournie par l'enregistrement du
# module d'intégration comme plugin (ci-dessous) — jamais réimplémentée ici.
from test_mirror_sync_run_integration import (
    _seed_family_and_product,
    _seed_reference,
    _set_sheet_policy,
)

pytest_plugins = ["conftest_mariadb", "test_mirror_sync_run_integration"]


def _add_product(session, family, category, *, serial, reference=None, client="",
                 statut="Expédié", public_token=""):
    from app.domain.models import Product

    product = Product(
        serial=serial,
        public_token=public_token or None,
        product_family_id=family.id,
        sous_ensemble_id=category.id,
        produit=category.nom,
        statut=statut,
        client=client,
        reference_id=reference.id if reference is not None else None,
    )
    session.add(product)
    session.flush()
    return product


def _payloads_by_serial(engine) -> dict[str, tuple[list[dict], str]]:
    from sqlalchemy import text

    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT serial, payload_json FROM mirror_public_product_sheets")
        ).mappings().all()
    return {row["serial"]: (json.loads(row["payload_json"]), row["payload_json"]) for row in rows}


def _payload_keys(payload: list[dict]) -> set[str]:
    return {item["key"] for item in payload}


def _nameplate_labels(payload: list[dict]) -> list[str]:
    item = next(i for i in payload if i["key"] == "_nameplate")
    block = json.loads(item["value"])
    return [row["label"] for sec in block["sections"] for row in sec["rows"]]


@pytest.fixture()
def spy_sync_events(monkeypatch):
    """Capture les événements système émis par la synchro (module mirror_sync)."""
    calls: list[dict] = []
    import app.domain.mirror_sync as ms

    def _spy(category, message, *, severity="error", metadata=None, dedup_key=None):
        calls.append({"category": category, "message": message, "severity": severity,
                      "metadata": metadata, "dedup_key": dedup_key})

    monkeypatch.setattr(ms, "record_system_event", _spy)
    return calls


@pytest.fixture()
def spy_policy_events(monkeypatch):
    """Capture les événements du repository de politiques (mode sûr §18)."""
    calls: list[dict] = []
    from app.domain.repositories import reference_publication as rp

    def _spy(category, message, *, severity="error", metadata=None, dedup_key=None):
        calls.append({"category": category, "message": message, "severity": severity,
                      "metadata": metadata, "dedup_key": dedup_key})

    monkeypatch.setattr(rp, "record_system_event", _spy)
    return calls


# ---------------------------------------------------------------------------
# REF-1 / REF-2 — champs de la fiche gouvernés par référence
# ---------------------------------------------------------------------------


def test_ref1_two_references_publish_different_fields(sync_env):
    """REF-1 : A publie ``statut``, B non → les DEUX payloads miroir vérifiés."""
    service, session, engine = sync_env
    family, category, product_a = _seed_family_and_product(session, serial="AA0001", statut="Expédié")
    ref_a = _seed_reference(session, category.id, family.id, code="REF-A", designation="Désignation A")
    ref_b = _seed_reference(session, category.id, family.id, code="REF-B", designation="Désignation B")
    product_a.reference_id = ref_a.id
    _add_product(session, family, category, serial="BB0002", reference=ref_b)
    _set_sheet_policy(session, ref_a.id, ["serial", "statut"])
    _set_sheet_policy(session, ref_b.id, ["serial"])
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result
    assert result["counts"]["mirror_public_product_sheets"] == 2

    payloads = _payloads_by_serial(engine)
    payload_a, _ = payloads["AA0001"]
    payload_b, raw_b = payloads["BB0002"]
    statut_a = next(i for i in payload_a if i["key"] == "statut")
    assert statut_a["value"] == "Expédié"
    # B : ``statut`` hors politique → ni la clé, ni la valeur, nulle part.
    assert "statut" not in _payload_keys(payload_b)
    assert "statut" not in raw_b
    # ``serial`` structurel : présent des deux côtés.
    assert "serial" in _payload_keys(payload_a)
    assert "serial" in _payload_keys(payload_b)


def test_ref2_unpublishing_a_field_purges_it_on_next_sync(sync_env):
    """REF-2 : publié → repassé interne → re-sync → valeur ABSENTE (DELETE+INSERT)."""
    service, session, engine = sync_env
    family, category, product = _seed_family_and_product(session, serial="AA0001", statut="Expédié")
    ref = _seed_reference(session, category.id, family.id, code="REF-A", designation="Désignation A")
    product.reference_id = ref.id
    product.client = "Kaiser-Confidentiel"
    _set_sheet_policy(session, ref.id, ["serial", "client"])
    session.commit()

    assert service.run(["public_product_sheet"])["status"] == "ok"
    payload, raw = _payloads_by_serial(engine)["AA0001"]
    assert "Kaiser-Confidentiel" in raw  # publié tant que la politique l'autorise

    _set_sheet_policy(session, ref.id, ["serial"])  # ``client`` repasse interne
    session.commit()

    assert service.run(["public_product_sheet"])["status"] == "ok"
    payload, raw = _payloads_by_serial(engine)["AA0001"]
    assert "client" not in _payload_keys(payload)
    assert "Kaiser-Confidentiel" not in raw
    from sqlalchemy import text

    with engine.connect() as conn:
        # La colonne miroir suit aussi (pas seulement le payload JSON).
        stored = conn.execute(
            text("SELECT client FROM mirror_public_product_sheets WHERE serial = 'AA0001'")
        ).scalar()
    assert stored is None


# ---------------------------------------------------------------------------
# REF-3 / REF-4 — plaque signalétique par référence (lignes field et specs)
# ---------------------------------------------------------------------------

_NAMEPLATE_TEMPLATE_FULL = {
    "enabled": True,
    "made_in_france": True,
    "sections": [
        {
            "title": "Identification",
            "rows": [
                {"label": "N° série", "kind": "field", "value": "serial"},
                {"label": "Client", "kind": "field", "value": "client"},
            ],
        },
        {"title": "Conformité", "rows": [{"label": "", "kind": "specs", "value": ""}]},
    ],
}


def _seed_two_products_with_nameplate(session):
    # v1.2.0 : les specs « Conformité » vivent sur la référence COMMERCIALE
    # (table commerciale) — posées sur la commerciale liée de chaque article.
    from app.domain.models import CommercialReferenceNameplateSpec
    from app.domain.repositories import NameplateRepository

    family, category, product_a = _seed_family_and_product(session, serial="AA0001", statut="Expédié")
    ref_a = _seed_reference(session, category.id, family.id, code="REF-A", designation="Désignation A")
    ref_b = _seed_reference(session, category.id, family.id, code="REF-B", designation="Désignation B")
    product_a.reference_id = ref_a.id
    product_a.client = "Kaiser"
    _add_product(session, family, category, serial="BB0002", reference=ref_b, client="Kaiser")
    session.add_all([
        CommercialReferenceNameplateSpec(
            reference_id=ref_a.commercial_reference_id,
            label="Alimentation", value="230 V ~ 50 Hz", sort_order=1,
        ),
        CommercialReferenceNameplateSpec(
            reference_id=ref_b.commercial_reference_id,
            label="Alimentation", value="115 V ~ 60 Hz", sort_order=1,
        ),
    ])
    NameplateRepository(session).set_template(_NAMEPLATE_TEMPLATE_FULL, None)
    return ref_a, ref_b


def test_ref3_nameplate_field_row_follows_each_reference_policy(sync_env):
    """REF-3 : gabarit avec ``field=client`` ; A l'autorise, B non → plaque A
    avec la valeur, plaque B sans (vérifié au PAYLOAD miroir, pas au HTML)."""
    service, session, engine = sync_env
    ref_a, ref_b = _seed_two_products_with_nameplate(session)
    _set_sheet_policy(session, ref_a.id, ["serial", "client", "nameplate_specs"])
    _set_sheet_policy(session, ref_b.id, ["serial", "nameplate_specs"])
    session.commit()

    assert service.run(["public_product_sheet"])["status"] == "ok"
    payloads = _payloads_by_serial(engine)
    payload_a, _ = payloads["AA0001"]
    payload_b, raw_b = payloads["BB0002"]
    assert "Client" in _nameplate_labels(payload_a)
    assert "Client" not in _nameplate_labels(payload_b)
    # La valeur du client n'atteint le miroir NULLE PART pour B (client n'est
    # pas non plus un champ publié de sa fiche).
    assert "Kaiser" not in raw_b


def test_ref4_nameplate_specs_follow_each_reference_policy(sync_env):
    """REF-4 : ``nameplate_specs`` chez A seulement → specs publiées pour A,
    absentes pour B (les lignes ``text``/``field`` autorisées restent)."""
    service, session, engine = sync_env
    ref_a, ref_b = _seed_two_products_with_nameplate(session)
    _set_sheet_policy(session, ref_a.id, ["serial", "nameplate_specs"])
    _set_sheet_policy(session, ref_b.id, ["serial"])
    session.commit()

    assert service.run(["public_product_sheet"])["status"] == "ok"
    payloads = _payloads_by_serial(engine)
    payload_a, raw_a = payloads["AA0001"]
    payload_b, raw_b = payloads["BB0002"]
    assert "Alimentation" in _nameplate_labels(payload_a)
    assert "230 V ~ 50 Hz" in raw_a
    assert "Alimentation" not in _nameplate_labels(payload_b)
    assert "115 V ~ 60 Hz" not in raw_b
    # Les lignes ``field`` autorisées de B restent publiées (serial).
    assert "N° série" in _nameplate_labels(payload_b)


# ---------------------------------------------------------------------------
# REF-5 — champs personnalisés ``custom:<id>`` par référence
# ---------------------------------------------------------------------------


def test_ref5_custom_field_policies_do_not_leak_across_references(sync_env):
    """REF-5 : même champ personnalisé, politiques différentes → la valeur de B
    ne part JAMAIS au miroir, celle de A oui — aucune fuite croisée."""
    service, session, engine = sync_env
    from app.domain.models import ProductCustomField, ProductCustomFieldValue

    family, category, product_a = _seed_family_and_product(session, serial="AA0001", statut="Expédié")
    ref_a = _seed_reference(session, category.id, family.id, code="REF-A", designation="Désignation A")
    ref_b = _seed_reference(session, category.id, family.id, code="REF-B", designation="Désignation B")
    product_a.reference_id = ref_a.id
    product_b = _add_product(session, family, category, serial="BB0002", reference=ref_b)
    field = ProductCustomField(field_key="couleur", label="Couleur")
    session.add(field)
    session.flush()
    session.add_all([
        ProductCustomFieldValue(product_id=product_a.id, field_id=field.id, value="Rouge-A"),
        ProductCustomFieldValue(product_id=product_b.id, field_id=field.id, value="Bleu-B-Secret"),
    ])
    _set_sheet_policy(session, ref_a.id, ["serial", f"custom:{field.id}"])
    _set_sheet_policy(session, ref_b.id, ["serial"])
    session.commit()

    assert service.run(["public_product_sheet"])["status"] == "ok"
    payloads = _payloads_by_serial(engine)
    payload_a, raw_a = payloads["AA0001"]
    payload_b, raw_b = payloads["BB0002"]
    custom_a = next(i for i in payload_a if i["key"] == f"custom_{field.id}")
    assert custom_a["value"] == "Rouge-A"
    assert f"custom_{field.id}" not in _payload_keys(payload_b)
    assert "Bleu-B-Secret" not in raw_b
    # Aucune fuite croisée : la valeur de B n'apparaît pas non plus chez A.
    assert "Bleu-B-Secret" not in raw_a
    from sqlalchemy import text

    with engine.connect() as conn:
        stored = conn.execute(
            text(
                "SELECT custom_values_json, visible_fields_json "
                "FROM mirror_public_product_sheets WHERE serial = 'BB0002'"
            )
        ).mappings().first()
    # Colonne dédiée ET descripteurs de B : vides du custom non publié.
    assert "Bleu-B-Secret" not in stored["custom_values_json"]
    assert f"custom_{field.id}" not in stored["visible_fields_json"]


# ---------------------------------------------------------------------------
# §9 — mandatory en conflit avec la politique de la référence
# ---------------------------------------------------------------------------


def test_s9_mandatory_field_forbidden_by_reference_alerts_and_never_publishes(
    sync_env, spy_sync_events
):
    """§9 : ligne ``field`` obligatoire dont le champ est interdit par la
    référence → alerte système PAR RÉFÉRENCE (code + champ), valeur JAMAIS
    publiée — la confidentialité gagne toujours."""
    service, session, engine = sync_env
    from app.domain.repositories import NameplateRepository

    family, category, product = _seed_family_and_product(session, serial="AA0001", statut="Expédié")
    ref = _seed_reference(session, category.id, family.id, code="REF-A", designation="Désignation A")
    product.reference_id = ref.id
    product.client = "Kaiser-Confidentiel"
    template = {
        "enabled": True,
        "made_in_france": True,
        "sections": [
            {
                "title": "Identification",
                "rows": [
                    {"label": "N° série", "kind": "field", "value": "serial"},
                    {"label": "Client", "kind": "field", "value": "client", "mandatory": True},
                ],
            },
        ],
    }
    NameplateRepository(session).set_template(template, None, can_edit_mandatory=True)
    _set_sheet_policy(session, ref.id, ["serial"])  # "client" interdit
    session.commit()

    assert service.run(["public_product_sheet"])["status"] == "ok"

    alerts = [c for c in spy_sync_events if str(c["dedup_key"] or "").startswith("nameplate_mandatory_unsynced")]
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert["severity"] == "warning"
    assert alert["dedup_key"] == "nameplate_mandatory_unsynced|REF-A|client"
    assert "REF-A" in alert["message"] and "client" in alert["message"]
    assert alert["metadata"]["reference_code"] == "REF-A"
    # La valeur n'est JAMAIS publiée malgré ``mandatory``.
    payload, raw = _payloads_by_serial(engine)["AA0001"]
    assert "Client" not in _nameplate_labels(payload)
    assert "Kaiser-Confidentiel" not in raw


def test_s9_no_alert_when_mandatory_field_is_published_by_reference(sync_env, spy_sync_events):
    """Contre-épreuve : le champ obligatoire est publié par la politique → aucune alerte."""
    service, session, engine = sync_env
    from app.domain.repositories import NameplateRepository

    family, category, product = _seed_family_and_product(session, serial="AA0001", statut="Expédié")
    ref = _seed_reference(session, category.id, family.id, code="REF-A", designation="Désignation A")
    product.reference_id = ref.id
    product.client = "Kaiser"
    template = {
        "enabled": True,
        "made_in_france": True,
        "sections": [
            {
                "title": "Identification",
                "rows": [{"label": "Client", "kind": "field", "value": "client", "mandatory": True}],
            },
        ],
    }
    NameplateRepository(session).set_template(template, None, can_edit_mandatory=True)
    _set_sheet_policy(session, ref.id, ["serial", "client"])
    session.commit()

    assert service.run(["public_product_sheet"])["status"] == "ok"
    alerts = [c for c in spy_sync_events if str(c["dedup_key"] or "").startswith("nameplate_mandatory_unsynced")]
    assert alerts == []
    payload, _ = _payloads_by_serial(engine)["AA0001"]
    assert "Client" in _nameplate_labels(payload)


# ---------------------------------------------------------------------------
# §18 — produit sans référence : publication minimale sûre, jamais la config globale
# ---------------------------------------------------------------------------


def test_s18_product_without_reference_gets_safe_minimum_and_logs(sync_env, spy_policy_events):
    """Produit sans ``reference_id`` → jeu minimal sûr du repository P1 + UN
    événement système. La config globale (qui « publie » statut par défaut) ne
    fait JAMAIS autorité : ``statut`` reste interne."""
    service, session, engine = sync_env
    from app.domain.repositories import AppSettingRepository

    _seed_family_and_product(session, serial="AA0001", statut="Expédié")
    # Config globale volontairement bavarde : elle ne doit PLUS rien gouverner.
    # Lot P5 : l'ex-setter n'écrit plus ces clés obsolètes — on sème le JSON
    # PRÉ-P5 brut (ce qui traîne réellement dans une base existante), ce qui
    # prouve au passage la tolérance de lecture.
    AppSettingRepository(session).set(
        AppSettingRepository.PUBLIC_PRODUCT_SHEET_SETTINGS,
        '{"fields": ["serial", "statut", "client"], "custom_field_ids": [], "bundle_fields": []}',
        None,
    )
    session.commit()

    assert service.run(["public_product_sheet"])["status"] == "ok"

    payload, raw = _payloads_by_serial(engine)["AA0001"]
    keys = _payload_keys(payload)
    assert {"serial", "product_family", "sous_ensemble"} <= keys
    assert "statut" not in keys  # la sélection globale n'a pas gouverné
    assert "client" not in keys
    # Événement §18 journalisé par le repository (mode sûr), une seule fois.
    safe_events = [c for c in spy_policy_events if c["dedup_key"] == "commercial_reference_publication_unknown|product_sheet"]
    assert len(safe_events) == 1
    assert safe_events[0]["severity"] == "warning"


# ---------------------------------------------------------------------------
# PORTAL-1 (§22) — la vue publique lit le même miroir : rien ne fuit
# ---------------------------------------------------------------------------


def test_portal1_public_view_omits_field_forbidden_by_reference(sync_env, monkeypatch):
    """PORTAL-1 : la fiche publique/portail (lecteur réel ``public_mirror``)
    d'un produit dont la référence interdit ``client`` ne contient la valeur
    nulle part — ni dans les champs affichés, ni dans les valeurs, ni dans les
    descripteurs de colonnes."""
    from app.domain import public_mirror

    service, session, engine = sync_env
    monkeypatch.setattr(public_mirror, "mirror_public_engine", lambda: engine)

    family, category, product = _seed_family_and_product(
        session, serial="AA0042", statut="Expédié", public_token="Tok7Qm2Lp9Rt"
    )
    ref = _seed_reference(session, category.id, family.id, code="REF-A", designation="Désignation A")
    product.reference_id = ref.id
    product.client = "Kaiser-Confidentiel"
    product.statut = "Expédié"
    _set_sheet_policy(session, ref.id, ["serial", "statut"])
    session.commit()

    assert service.run(["public_product_sheet"])["status"] == "ok"

    sheet = public_mirror.read_public_product_by_token("Tok7Qm2Lp9Rt")
    assert sheet is not None
    assert sheet["serial"] == "AA0042"
    # Le champ autorisé est là, avec sa valeur.
    assert any(item["key"] == "statut" and item["value"] == "Expédié" for item in sheet["payload"])
    # Le champ interdit n'existe nulle part dans la fiche restituée.
    dumped = json.dumps(sheet, ensure_ascii=False, default=str)
    assert "Kaiser-Confidentiel" not in dumped
    assert all(item["key"] != "client" for item in sheet["payload"])
    assert all(field["key"] != "client" for field in sheet["visible_fields"])
