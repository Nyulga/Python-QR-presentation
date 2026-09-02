"""Plaque signalétique — synchro miroir → lecture publique (#6, lot 3).

Tests unitaires purs (sans base) : le bloc plaque est publié comme entrée « méta »
``_nameplate`` dans le payload miroir (comme ``_sav_*``), exclue de l'affichage
des champs, et re-décodée en dict structuré ``nameplate`` à la lecture.
"""

from __future__ import annotations

import json

from app.domain.public_mirror import _map_public_product_row


def test_nameplate_meta_decoded_and_excluded_from_visible_payload():
    block = {
        "made_in_france": True,
        "sections": [
            {"title": "Identité", "rows": [{"label": "Fabricant", "value": "INNLED"}]},
            {
                "title": "Conformité",
                "rows": [
                    {"label": "Alimentation", "value": "230 V ~ 50 Hz"},
                    {"label": "Puissance", "value": "240 W"},
                ],
            },
        ],
    }
    payload = [
        {"key": "serial", "label": "N° de série", "value": "AA0057"},
        {"key": "_nameplate", "label": "", "value": json.dumps(block, ensure_ascii=False)},
    ]
    row = {"serial": "AA0057", "product_family_id": 1, "payload_json": json.dumps(payload)}

    mapped = _map_public_product_row(row, "AA0057")

    # La clé méta n'apparaît jamais comme champ affiché.
    assert "_nameplate" not in [item["key"] for item in mapped["payload"]]
    # Décodée en dict structuré.
    np = mapped["nameplate"]
    assert np is not None
    assert np["made_in_france"] is True
    assert [s["title"] for s in np["sections"]] == ["Identité", "Conformité"]
    assert np["sections"][0]["rows"][0]["value"] == "INNLED"
    assert [r["label"] for r in np["sections"][1]["rows"]] == ["Alimentation", "Puissance"]


def test_resolve_sections_text_field_specs():
    """Le résolveur transforme un gabarit (text/field/specs) en lignes concrètes."""
    from app.domain.repositories import NameplateRepository

    sections = [
        {"title": "Identité", "rows": [{"label": "Fabricant", "kind": "text", "value": "INNLED"}]},
        {
            "title": "Identification",
            "rows": [
                {"label": "N° série", "kind": "field", "value": "serial"},
                {"label": "Client", "kind": "field", "value": "client"},  # vide → retiré
            ],
        },
        {"title": "Conformité", "rows": [{"label": "", "kind": "specs", "value": ""}]},
    ]
    product_values = {"serial": "AA0057", "client": ""}
    reference_specs = [{"label": "Alimentation", "value": "230 V"}]

    resolved = NameplateRepository.resolve_sections(sections, product_values, reference_specs)

    assert [s["title"] for s in resolved] == ["Identité", "Identification", "Conformité"]
    # text : valeur telle quelle.
    assert resolved[0]["rows"][0] == {"label": "Fabricant", "value": "INNLED"}
    # field : serial rempli, client vide → seule la ligne serial reste.
    assert resolved[1]["rows"] == [{"label": "N° série", "value": "AA0057"}]
    # specs : déployé depuis la référence.
    assert resolved[2]["rows"] == [{"label": "Alimentation", "value": "230 V"}]


def test_resolve_sections_without_allowed_fields_is_unconstrained():
    """Fiche interne (mission Sync SQL, R3) : ``resolve_sections`` appelée SANS
    ``allowed_fields`` (comme le fait la fiche produit interne) reste totalement
    non contrainte — comportement identique à avant la mission, quel que soit
    le champ ``field`` du gabarit."""
    from app.domain.repositories import NameplateRepository

    sections = [
        {
            "title": "Identification",
            "rows": [
                {"label": "N° série", "kind": "field", "value": "serial"},
                {"label": "Client", "kind": "field", "value": "client"},
            ],
        },
    ]
    product_values = {"serial": "AA0057", "client": "Kaiser"}

    resolved = NameplateRepository.resolve_sections(sections, product_values, [])

    labels = [row["label"] for sec in resolved for row in sec["rows"]]
    # Aucune contrainte : les DEUX lignes sortent, "client" y compris — la
    # sélection de la Sync SQL n'affecte jamais ce chemin (allowed_fields=None).
    assert labels == ["N° série", "Client"]


def test_resolve_sections_allowed_fields_none_explicit_matches_default():
    """``allowed_fields=None`` explicite (valeur par défaut) ⇔ omis : même résultat."""
    from app.domain.repositories import NameplateRepository

    sections = [{"title": "T", "rows": [{"label": "Client", "kind": "field", "value": "client"}]}]
    product_values = {"client": "Kaiser"}

    default_call = NameplateRepository.resolve_sections(sections, product_values, [])
    explicit_none = NameplateRepository.resolve_sections(sections, product_values, [], allowed_fields=None)

    assert default_call == explicit_none


def test_resolve_sections_allowed_fields_constrains_field_and_specs_rows():
    """``allowed_fields`` (chemin miroir) filtre les lignes ``field`` par leur clé
    produit ET, depuis le lot P2, les lignes ``specs`` par le pseudo-champ
    ``nameplate_specs`` de la politique de la référence ; seules les lignes
    ``text`` (identité fabricant) restent toujours libres.

    Évolution CONSCIENTE (brief P2 §2) : avant le lot, les specs n'étaient
    jamais filtrées sur le chemin miroir — elles sont désormais gouvernées.
    Le chemin interne (``allowed_fields=None``) reste couvert plus haut,
    inchangé."""
    from app.domain.repositories import NameplateRepository
    from app.domain.repositories.nameplate import NAMEPLATE_SPECS_FIELD_KEY

    sections = [
        {
            "title": "Identité",
            "rows": [{"label": "Fabricant", "kind": "text", "value": "INNLED"}],
        },
        {
            "title": "Identification",
            "rows": [
                {"label": "N° série", "kind": "field", "value": "serial"},
                {"label": "Client", "kind": "field", "value": "client"},
            ],
        },
        {"title": "Conformité", "rows": [{"label": "", "kind": "specs", "value": ""}]},
    ]
    product_values = {"serial": "AA0057", "client": "Kaiser"}
    reference_specs = [{"label": "Alimentation", "value": "230 V"}]

    # Politique sans ``nameplate_specs`` → les specs disparaissent du miroir.
    resolved = NameplateRepository.resolve_sections(
        sections, product_values, reference_specs, allowed_fields={"serial"}
    )
    labels_by_section = {sec["title"]: [row["label"] for row in sec["rows"]] for sec in resolved}
    # text : jamais filtré.
    assert labels_by_section["Identité"] == ["Fabricant"]
    # field : seul "serial" est dans allowed_fields → "client" disparaît.
    assert labels_by_section["Identification"] == ["N° série"]
    # specs : non autorisées par la politique → section entière retirée.
    assert "Conformité" not in labels_by_section

    # Politique avec ``nameplate_specs`` → les specs sont publiées.
    resolved_with_specs = NameplateRepository.resolve_sections(
        sections,
        product_values,
        reference_specs,
        allowed_fields={"serial", NAMEPLATE_SPECS_FIELD_KEY},
    )
    specs_section = next(s for s in resolved_with_specs if s["title"] == "Conformité")
    assert specs_section["rows"] == [{"label": "Alimentation", "value": "230 V"}]


def test_resolve_sections_drops_empty_section():
    """Une section dont aucune ligne ne se résout est retirée."""
    from app.domain.repositories import NameplateRepository

    sections = [{"title": "Vide", "rows": [{"label": "Client", "kind": "field", "value": "client"}]}]
    resolved = NameplateRepository.resolve_sections(sections, {"client": ""}, [])
    assert resolved == []


def test_nameplate_absent_when_no_meta():
    payload = [{"key": "serial", "label": "N° de série", "value": "AA0001"}]
    row = {"serial": "AA0001", "product_family_id": 1, "payload_json": json.dumps(payload)}
    mapped = _map_public_product_row(row, "AA0001")
    assert mapped["nameplate"] is None


def test_nameplate_none_on_corrupt_json():
    payload = [{"key": "_nameplate", "label": "", "value": "{pas du json"}]
    row = {"serial": "AA0001", "product_family_id": 1, "payload_json": json.dumps(payload)}
    mapped = _map_public_product_row(row, "AA0001")
    assert mapped["nameplate"] is None
