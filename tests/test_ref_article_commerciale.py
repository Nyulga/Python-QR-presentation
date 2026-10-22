"""Références ARTICLE / COMMERCIALES (mission v1.2.0) — fichier de tests dédié.

Trois groupes (brief) :
- **A (socle)** : CRUD du catalogue commercial (création/édition/archivage),
  lien article → commerciale OBLIGATOIRE (auto-création au même code,
  réutilisation, re-liaison), suppression d'une commerciale bloquée si liée.
  (Le seed de la migration 0026 est prouvé sur MariaDB réelle dans
  ``tests/test_ref_article_commerciale_migration.py``.)
- **B (public = commerciale)** : les surfaces publiques (miroir fiche + bundle,
  plaque, documents logistique, aperçu intranet) affichent le code/la
  désignation de la COMMERCIALE et appliquent SA politique — avec un jeu de
  données où article ≠ commerciale pour prouver la distinction.
- **C (interne = article)** : files QC, scan, verrou stock, tableaux restent
  sur la référence ARTICLE (la non-régression du correctif v1.1.0 est rejouée
  par ``tests/test_fix_qc_regles_par_reference.py``, INTACT).

SQLite en mémoire (marqueur ``unit`` automatique).
"""

from __future__ import annotations

import json

import pytest

from app.domain.models import Category, CommercialReference, ProductFamily, Reference
from app.domain.repositories import (
    DEFAULT_REFERENCE_PUBLICATION,
    CommercialReferencePublicationRepository,
    CommercialReferenceRepository,
    ReferenceRepository,
)

# Fixtures ``sync_env``/``rma_env`` (MariaDB testcontainers, auto-skip sans
# Docker) + aides partagées du chemin miroir réel — pour le groupe B d'intégration.
pytest_plugins = [
    "conftest_mariadb",
    "test_mirror_sync_run_integration",
    "test_mirror_sync_rma_s5",
]


def _make_catalog(db) -> tuple[int, int]:
    family = ProductFamily(name="Muza")
    db.add(family)
    db.flush()
    category = Category(nom="Caisson Muza", family_id=family.id)
    db.add(category)
    db.flush()
    return family.id, category.id


# ═════════════════════════════════════════════════════════════════════════════
# A — Socle : catalogue commercial + lien article obligatoire
# ═════════════════════════════════════════════════════════════════════════════


def test_a_commercial_crud_et_archivage(db_session):
    repo = CommercialReferenceRepository(db_session)

    created = repo.add("MUZA-T4", "Projecteur Muza T4")
    assert created is not None and created["code"] == "MUZA-T4"
    # Doublon de code refusé, existant non écrasé.
    assert repo.add("MUZA-T4", "Autre désignation") is None
    assert repo.by_code("MUZA-T4")["designation"] == "Projecteur Muza T4"

    # Édition (code + désignation), unicité préservée.
    other = repo.add("MUZA-T5", "")
    assert repo.update(other["id"], "MUZA-T4", "collision") is False
    assert repo.update(other["id"], "MUZA-T5B", "Variante B") is True
    assert repo.by_id(other["id"])["code"] == "MUZA-T5B"

    # Archivage : sort des listes actives, reste au catalogue d'administration.
    assert repo.set_active(other["id"], False) is True
    actives = {ref["code"] for ref in repo.list_all(include_inactive=False)}
    assert "MUZA-T5B" not in actives and "MUZA-T4" in actives
    assert {ref["code"] for ref in repo.list_all()} == {"MUZA-T4", "MUZA-T5B"}


def test_a_commercial_creation_pose_la_politique_par_defaut(db_session):
    repo = CommercialReferenceRepository(db_session)
    created = repo.add("MUZA-T4", "Projecteur")
    policy = CommercialReferencePublicationRepository(db_session).policy(created["id"])
    assert policy == {
        "product_sheet": list(DEFAULT_REFERENCE_PUBLICATION["product_sheet"]),
        "bundle": list(DEFAULT_REFERENCE_PUBLICATION["bundle"]),
    }


def test_a_article_exige_sa_commerciale_au_schema(db_session):
    """Le lien est NOT NULL : un article construit sans commerciale ne passe pas."""
    from sqlalchemy.exc import IntegrityError

    _, category_id = _make_catalog(db_session)
    db_session.add(Reference(sous_ensemble_id=category_id, code="TPN52"))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_a_article_add_auto_cree_ou_reutilise_la_commerciale(db_session):
    _, category_id = _make_catalog(db_session)
    refs = ReferenceRepository(db_session)
    commercials = CommercialReferenceRepository(db_session)

    # Sans lien explicite : auto-création d'une commerciale au MÊME code.
    ref_a = refs.add(category_id, "TPN52", "Tête T4 CCT")
    com_a = commercials.by_code("TPN52")
    assert com_a is not None
    assert ref_a["commercial_reference_id"] == com_a["id"]
    assert com_a["designation"] == "Tête T4 CCT"

    # Une commerciale EXISTANTE au même code est réutilisée (jamais dupliquée,
    # désignation existante conservée) — plusieurs articles peuvent la partager.
    ref_b = refs.add(category_id, "TPN52", "ne devrait pas écraser")
    assert ref_b is None  # code article en doublon : création article refusée
    com_b = commercials.add("MUZA-PUB", "Désignation commerciale")
    ref_c = refs.add(category_id, "TPN53", "Tête RVB", commercial_reference_id=com_b["id"])
    assert ref_c["commercial_reference_id"] == com_b["id"]
    # Lien explicite : AUCUNE commerciale « TPN53 » créée en douce.
    assert commercials.by_code("TPN53") is None


def test_a_article_update_re_lie_vers_une_commerciale_existante(db_session):
    _, category_id = _make_catalog(db_session)
    refs = ReferenceRepository(db_session)
    commercials = CommercialReferenceRepository(db_session)
    ref = refs.add(category_id, "TPN52", "Tête T4 CCT")
    target = commercials.add("MUZA-T4", "Projecteur")

    # Re-liaison vers une commerciale existante.
    assert refs.update(ref["id"], "TPN52", "Tête T4 CCT", commercial_reference_id=target["id"])
    assert refs.by_id(ref["id"])["commercial_reference_id"] == target["id"]
    # Id inconnu → échec, lien inchangé ; sans id → lien inchangé.
    assert not refs.update(ref["id"], "TPN52", "x", commercial_reference_id=999_999)
    assert refs.update(ref["id"], "TPN52", "Tête T4 CCT v2")
    assert refs.by_id(ref["id"])["commercial_reference_id"] == target["id"]


def test_a_suppression_commerciale_bloquee_si_liee(db_session):
    _, category_id = _make_catalog(db_session)
    refs = ReferenceRepository(db_session)
    commercials = CommercialReferenceRepository(db_session)
    ref = refs.add(category_id, "TPN52", "Tête T4 CCT")
    commercial_id = int(ref["commercial_reference_id"])

    deleted, code, blockers = commercials.delete_unused(commercial_id)
    assert (deleted, code, blockers) == (False, "TPN52", 1)
    assert commercials.by_id(commercial_id) is not None

    # Une fois l'article re-lié ailleurs, la suppression passe.
    target = commercials.add("MUZA-T4", "")
    assert refs.update(ref["id"], "TPN52", "", commercial_reference_id=target["id"])
    deleted, code, blockers = commercials.delete_unused(commercial_id)
    assert (deleted, code, blockers) == (True, "TPN52", 0)


def test_a_get_or_create_reutilise_le_code_existant(db_session):
    commercials = CommercialReferenceRepository(db_session)
    first = commercials.add("MUZA-T4", "Désignation d'origine")
    again = commercials.get_or_create("MUZA-T4", "autre désignation")
    assert again["id"] == first["id"]
    assert again["designation"] == "Désignation d'origine"
    fresh = commercials.get_or_create("MUZA-T9", "Nouvelle")
    assert fresh["id"] != first["id"]


def test_a_codes_by_article_reference_ids_resout_la_commerciale(db_session):
    """Résolution groupée article → identité commerciale (documents logistique)."""
    _, category_id = _make_catalog(db_session)
    refs = ReferenceRepository(db_session)
    commercials = CommercialReferenceRepository(db_session)
    com = commercials.add("MUZA-T4", "Projecteur Muza T4")
    ref_a = refs.add(category_id, "TPN52", "Tête T4 CCT", commercial_reference_id=com["id"])
    ref_b = refs.add(category_id, "TPN53", "Tête RVB")  # auto-créée TPN53

    resolved = commercials.codes_by_article_reference_ids([ref_a["id"], ref_b["id"], None])
    assert resolved[ref_a["id"]] == {
        "id": com["id"],
        "code": "MUZA-T4",
        "designation": "Projecteur Muza T4",
    }
    assert resolved[ref_b["id"]]["code"] == "TPN53"


def test_a_commercial_archivage_ne_touche_pas_les_articles(db_session):
    _, category_id = _make_catalog(db_session)
    refs = ReferenceRepository(db_session)
    ref = refs.add(category_id, "TPN52", "Tête T4 CCT")
    commercials = CommercialReferenceRepository(db_session)
    assert commercials.set_active(int(ref["commercial_reference_id"]), False)
    # L'article garde son lien et reste actif.
    row = refs.by_id(ref["id"])
    assert row["commercial_reference_id"] == ref["commercial_reference_id"]
    assert row["is_active"] is True


def test_a_commercial_sans_article_admet_les_champs_globaux_seulement(db_session):
    """Validation ``custom:<id>`` côté commercial : union des articles liés ;
    sans article lié, seuls les champs GLOBAUX actifs sont admissibles."""
    from app.core.security import hash_password
    from app.domain.models import User
    from app.domain.repositories import ProductFieldRepository

    user = User(
        username="com-a", password_hash=hash_password("Sup3r-Secret-Pwd!"), role="admin"
    )
    db_session.add(user)
    db_session.flush()
    _, category_id = _make_catalog(db_session)
    fields = ProductFieldRepository(db_session)
    f_global = fields.add("Couleur", 1, user)
    f_cat = fields.add("Poids", 2, user, category_id=category_id)
    db_session.flush()

    commercials = CommercialReferenceRepository(db_session)
    pub = CommercialReferencePublicationRepository(db_session)

    orphan = commercials.add("SANS-ARTICLE", "")
    keys = ["serial", f"custom:{f_global.id}"]
    assert pub.replace_surface(orphan["id"], "product_sheet", keys, None) == keys
    with pytest.raises(ValueError):
        pub.replace_surface(
            orphan["id"], "product_sheet", ["serial", f"custom:{f_cat.id}"], None
        )

    # Liée à un article du sous-ensemble : le champ du sous-ensemble devient admissible.
    linked = commercials.add("AVEC-ARTICLE", "")
    ReferenceRepository(db_session).add(
        category_id, "TPN52", "", commercial_reference_id=linked["id"]
    )
    keys2 = ["serial", f"custom:{f_cat.id}"]
    assert pub.replace_surface(linked["id"], "product_sheet", keys2, None) == keys2


def test_a_commercial_reference_model_unique_code(db_session):
    from sqlalchemy.exc import IntegrityError

    db_session.add(CommercialReference(code="MUZA-T4"))
    db_session.flush()
    db_session.add(CommercialReference(code="MUZA-T4"))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


# ═════════════════════════════════════════════════════════════════════════════
# A-UI — Formulaire 4 champs de la carte article (correctif UI v1.2.1)
# ═════════════════════════════════════════════════════════════════════════════


class _Form(dict):
    """Mini-formulaire pour ``save_product_references`` (get + getlist)."""

    def getlist(self, key):
        value = self.get(key, [])
        return value if isinstance(value, list) else [value]


def _make_user(db):
    from app.core.security import hash_password
    from app.domain.models import User

    user = User(
        username="ui-4champs", password_hash=hash_password("Sup3r-Secret-Pwd!"), role="admin"
    )
    db.add(user)
    db.flush()
    return user


def test_ui_creation_4_champs_vides_auto_cree_au_meme_code(db_session):
    """Champs commerciaux VIDES à la création → commerciale au même code et à
    la même désignation que l'article (comportement migration conservé)."""
    from app.application.catalogue.references import enregistrer_references

    _, category_id = _make_catalog(db_session)
    user = _make_user(db_session)
    result = enregistrer_references(
        db_session,
        _Form(
            {
                "reference_category_id": str(category_id),
                "new_reference_code": "INT-52",
                "new_reference_designation": "Désignation interne",
                "new_reference_commercial_code": "",
                "new_reference_commercial_designation": "",
            }
        ),
        user,
    )
    assert result["new_reference"] is True
    commercial = CommercialReferenceRepository(db_session).by_code("INT-52")
    assert commercial is not None
    assert commercial["designation"] == "Désignation interne"


def test_ui_creation_4_champs_renseignes(db_session):
    """Code + désignation commerciaux saisis → commerciale créée telle quelle ;
    un code DÉJÀ au catalogue RE-LIE l'article (partage) et la désignation
    saisie met à jour l'identité publique commune."""
    from app.application.catalogue.references import enregistrer_references

    _, category_id = _make_catalog(db_session)
    user = _make_user(db_session)
    commercials = CommercialReferenceRepository(db_session)
    refs = ReferenceRepository(db_session)

    enregistrer_references(
        db_session,
        _Form(
            {
                "reference_category_id": str(category_id),
                "new_reference_code": "INT-52",
                "new_reference_designation": "Interne",
                "new_reference_commercial_code": "PUB-T4",
                "new_reference_commercial_designation": "Projecteur public T4",
            }
        ),
        user,
    )
    commercial = commercials.by_code("PUB-T4")
    assert commercial is not None
    assert commercial["designation"] == "Projecteur public T4"
    assert refs.by_code("INT-52")["commercial_reference_id"] == commercial["id"]
    assert commercials.by_code("INT-52") is None  # pas de doublon auto en douce

    # Second article sur le MÊME code commercial → re-liaison, désignation mise
    # à jour (identité publique commune).
    enregistrer_references(
        db_session,
        _Form(
            {
                "reference_category_id": str(category_id),
                "new_reference_code": "INT-53",
                "new_reference_designation": "Interne 53",
                "new_reference_commercial_code": "PUB-T4",
                "new_reference_commercial_designation": "Projecteur public T4 v2",
            }
        ),
        user,
    )
    assert refs.by_code("INT-53")["commercial_reference_id"] == commercial["id"]
    assert commercials.by_id(commercial["id"])["designation"] == "Projecteur public T4 v2"


def test_ui_edition_re_liaison_par_code_et_orpheline_conservee(db_session):
    """Changer le code commercial sur une carte = RE-LIAISON (get_or_create),
    jamais un renommage ; la commerciale précédente, devenue orpheline, RESTE
    en base (règle PO : aucune suppression silencieuse)."""
    from app.application.catalogue.references import enregistrer_references

    _, category_id = _make_catalog(db_session)
    user = _make_user(db_session)
    commercials = CommercialReferenceRepository(db_session)
    refs = ReferenceRepository(db_session)
    ref = refs.add(category_id, "INT-52", "Interne")  # commerciale auto INT-52
    previous_id = int(ref["commercial_reference_id"])

    result = enregistrer_references(
        db_session,
        _Form(
            {
                "reference_id[]": [str(ref["id"])],
                f"reference_code_{ref['id']}": "INT-52",
                f"reference_designation_{ref['id']}": "Interne",
                f"reference_commercial_code_{ref['id']}": "PUB-NEUF",
                f"reference_commercial_designation_{ref['id']}": "Identité neuve",
            }
        ),
        user,
    )
    assert result["renamed"] == 1
    linked = commercials.by_article_reference_id(ref["id"])
    assert linked["code"] == "PUB-NEUF" and linked["designation"] == "Identité neuve"
    # L'ancienne commerciale n'est NI renommée NI supprimée.
    previous = commercials.by_id(previous_id)
    assert previous is not None and previous["code"] == "INT-52"


def test_ui_edition_designation_partagee_vaut_pour_tous(db_session):
    """Désignation commerciale saisie sur UNE carte → mise à jour de la
    commerciale LIÉE, donc visible depuis toutes les cartes qui la partagent ;
    champs commerciaux vides à l'édition = inchangés (lien jamais vidé)."""
    from app.application.catalogue.references import enregistrer_references

    _, category_id = _make_catalog(db_session)
    user = _make_user(db_session)
    commercials = CommercialReferenceRepository(db_session)
    refs = ReferenceRepository(db_session)
    shared = commercials.add("PUB-T4", "Avant")
    ref_a = refs.add(category_id, "INT-A", "", commercial_reference_id=shared["id"])
    ref_b = refs.add(category_id, "INT-B", "", commercial_reference_id=shared["id"])

    enregistrer_references(
        db_session,
        _Form(
            {
                "reference_id[]": [str(ref_a["id"])],
                f"reference_code_{ref_a['id']}": "INT-A",
                f"reference_designation_{ref_a['id']}": "",
                f"reference_commercial_code_{ref_a['id']}": "PUB-T4",
                f"reference_commercial_designation_{ref_a['id']}": "Après",
            }
        ),
        user,
    )
    assert commercials.by_id(shared["id"])["designation"] == "Après"
    assert commercials.by_article_reference_id(ref_b["id"])["designation"] == "Après"

    # Champs commerciaux vides à l'édition → rien ne bouge.
    enregistrer_references(
        db_session,
        _Form(
            {
                "reference_id[]": [str(ref_b["id"])],
                f"reference_code_{ref_b['id']}": "INT-B",
                f"reference_designation_{ref_b['id']}": "",
                f"reference_commercial_code_{ref_b['id']}": "",
                f"reference_commercial_designation_{ref_b['id']}": "",
            }
        ),
        user,
    )
    assert refs.by_id(ref_b["id"])["commercial_reference_id"] == shared["id"]
    assert commercials.by_id(shared["id"])["designation"] == "Après"


def test_ui_carte_article_rend_les_4_champs_et_le_hint_partage(client, sqlite_session_factory):
    """Rendu HTTP de /products/attributes : 4 champs éditables (article +
    commerciale), hint « partagée par N », et sections Plaque + Publication de
    retour sur la carte article (formulaires POST commerciaux)."""
    from app.core.security import hash_password
    from app.domain.models import User

    db = sqlite_session_factory()
    try:
        db.add(
            User(
                username="ui_cartes",
                password_hash=hash_password("Sup3r-Secret-Pwd!"),
                role="superadmin",
            )
        )
        family_id, category_id = _make_catalog(db)
        commercials = CommercialReferenceRepository(db)
        refs = ReferenceRepository(db)
        shared = commercials.add("PUB-T4", "Projecteur public T4")
        ref_a = refs.add(category_id, "INT-A", "Interne A", commercial_reference_id=shared["id"])
        refs.add(category_id, "INT-B", "Interne B", commercial_reference_id=shared["id"])
        db.commit()
    finally:
        db.close()

    login = client.post(
        "/api/mobile/login", json={"username": "ui_cartes", "password": "Sup3r-Secret-Pwd!"}
    )
    assert login.status_code == 200, login.text
    page = client.get(
        "/products/attributes",
        params={"product_family_id": family_id, "category_id": category_id},
    )
    assert page.status_code == 200, page.text
    html = page.text
    # 4 champs de la carte INT-A : identité article + identité commerciale.
    assert f'name="reference_code_{ref_a["id"]}" value="INT-A"' in html
    assert f'name="reference_commercial_code_{ref_a["id"]}" value="PUB-T4"' in html
    assert f'name="reference_commercial_designation_{ref_a["id"]}" value="Projecteur public T4"' in html
    # Hint de partage (2 articles sur PUB-T4).
    assert "partagée par" in html and "2" in html
    # Sections de retour sur la carte : POST commerciaux, pas de fenêtre dédiée.
    assert 'action="/products/commercial-references/nameplate"' in html
    assert 'action="/products/commercial-references/publication"' in html
    assert f'name="commercial_id" value="{shared["id"]}"' in html
    assert 'href="/products/commercial-references"' not in html


# ═════════════════════════════════════════════════════════════════════════════
# B — Public = COMMERCIALE (jeu de données article ≠ commerciale)
# ═════════════════════════════════════════════════════════════════════════════


def _seed_distinct_identities(db):
    """Produit AA0001 → article INT-52 « Désignation interne » → commerciale
    PUB-T4 « Projecteur public T4 » : les deux identités DIFFÈRENT pour que
    chaque assertion prouve laquelle est lue."""
    from app.domain.models import Product

    family_id, category_id = _make_catalog(db)
    commercial = CommercialReferenceRepository(db).add("PUB-T4", "Projecteur public T4")
    article = ReferenceRepository(db).add(
        category_id, "INT-52", "Désignation interne", commercial_reference_id=commercial["id"]
    )
    product = Product(
        serial="AA0001",
        product_family_id=family_id,
        sous_ensemble_id=category_id,
        produit="Caisson Muza",
        statut="Expédié",
        reference_id=article["id"],
    )
    db.add(product)
    db.flush()
    return family_id, category_id, article, commercial, product


def test_b_apercu_fiche_publique_affiche_la_commerciale(db_session):
    """Aperçu intranet (§20) : identité publiée = COMMERCIALE, politique = celle
    de la commerciale — l'identité article n'apparaît nulle part."""
    from app.web.routes.public_sheet_preview import _public_sheet_preview_rows

    _, _, article, commercial, _ = _seed_distinct_identities(db_session)
    CommercialReferencePublicationRepository(db_session).replace_surface(
        commercial["id"],
        "product_sheet",
        ["serial", "reference_code", "reference_designation"],
        None,
    )
    db_session.commit()

    rows = _public_sheet_preview_rows(db_session)
    by_key = {row["key"]: row for row in rows}
    assert by_key["reference_code"]["value"] == "PUB-T4"
    assert by_key["reference_designation"]["value"] == "Projecteur public T4"
    assert by_key["reference_code"]["source"] == "commercial_references.code"
    rendered = json.dumps(rows, ensure_ascii=False, default=str)
    assert "INT-52" not in rendered
    assert "Désignation interne" not in rendered


def test_b_apercu_fiche_suit_la_politique_commerciale_pas_article(db_session):
    """La politique ARTICLE (historique, conservée en base) n'a plus d'effet :
    seule celle de la COMMERCIALE gouverne l'aperçu."""
    from app.domain.repositories import ReferencePublicationRepository
    from app.web.routes.public_sheet_preview import _public_sheet_preview_rows

    _, _, article, commercial, _ = _seed_distinct_identities(db_session)
    # Article : politique « riche » (statut publié) — ne doit PAS être lue.
    ReferencePublicationRepository(db_session).replace_surface(
        article["id"], "product_sheet", ["serial", "statut", "reference_code"], None
    )
    # Commerciale : minimale (serial seul).
    CommercialReferencePublicationRepository(db_session).replace_surface(
        commercial["id"], "product_sheet", ["serial"], None
    )
    db_session.commit()

    rows = _public_sheet_preview_rows(db_session)
    by_key = {row["key"]: row for row in rows}
    assert by_key["serial"]["selected"] is True
    assert by_key["statut"]["selected"] is False
    assert "reference_code" not in by_key  # non publié par la commerciale


def test_b_documents_logistique_portent_la_commerciale(db_session):
    """Packing list / bon de livraison : l'enrichissement des lignes (snapshot
    pris dans la route logistique) pose l'identité COMMERCIALE — le helper
    interne historique reste ARTICLE (tableaux Produits/QC)."""
    from app.application.commercial_reference_labels import (
        attach_commercial_reference_labels,
    )
    from app.application.reference_labels import attach_reference_labels

    _, _, article, commercial, _ = _seed_distinct_identities(db_session)
    rows = [{"serial": "AA0001", "reference_id": article["id"]}]
    attach_commercial_reference_labels(db_session, rows)
    assert rows[0]["reference_code"] == "PUB-T4"
    assert rows[0]["reference_designation"] == "Projecteur public T4"

    internal_rows = [{"serial": "AA0001", "reference_id": article["id"]}]
    attach_reference_labels(db_session, internal_rows)
    assert internal_rows[0]["reference_code"] == "INT-52"
    assert internal_rows[0]["reference_designation"] == "Désignation interne"


def test_b_miroir_fiche_et_plaque_affichent_la_commerciale(sync_env):
    """Chemin miroir RÉEL : payload fiche + plaque = identité/politique/specs de
    la COMMERCIALE ; l'identité ARTICLE n'atteint jamais le miroir."""
    from test_mirror_sync_run_integration import _seed_family_and_product

    from app.domain.models import CommercialReferenceNameplateSpec
    from app.domain.repositories import NameplateRepository

    service, session, engine = sync_env
    family, category, product = _seed_family_and_product(
        session, serial="AA0001", statut="Expédié"
    )
    commercial = CommercialReferenceRepository(session).add("PUB-T4", "Projecteur public T4")
    article = ReferenceRepository(session).add(
        category.id, "INT-52", "Désignation interne", commercial_reference_id=commercial["id"]
    )
    product.reference_id = article["id"]
    CommercialReferencePublicationRepository(session).replace_surface(
        commercial["id"],
        "product_sheet",
        ["serial", "reference_code", "reference_designation", "nameplate_specs"],
        None,
    )
    session.add(
        CommercialReferenceNameplateSpec(
            reference_id=commercial["id"], label="Alimentation", value="230 V ~ 50 Hz"
        )
    )
    NameplateRepository(session).set_template(
        {
            "enabled": True,
            "made_in_france": True,
            "sections": [
                {
                    "title": "Identification",
                    "rows": [
                        {"label": "Référence", "kind": "field", "value": "reference_code"},
                    ],
                },
                {"title": "Conformité", "rows": [{"label": "", "kind": "specs", "value": ""}]},
            ],
        },
        None,
    )
    session.commit()

    assert service.run(["public_product_sheet"])["status"] == "ok"
    from sqlalchemy import text

    with engine.connect() as conn:
        raw = conn.execute(
            text("SELECT payload_json FROM mirror_public_product_sheets")
        ).scalar()
    payload = json.loads(raw)
    by_key = {item["key"]: item for item in payload}
    assert by_key["reference_code"]["value"] == "PUB-T4"
    assert by_key["reference_designation"]["value"] == "Projecteur public T4"
    nameplate = json.loads(by_key["_nameplate"]["value"])
    flat = [
        (row["label"], row["value"])
        for section in nameplate["sections"]
        for row in section["rows"]
    ]
    assert ("Référence", "PUB-T4") in flat
    assert ("Alimentation", "230 V ~ 50 Hz") in flat
    # L'identité ARTICLE ne fuit NULLE PART dans le miroir.
    assert "INT-52" not in raw
    assert "Désignation interne" not in raw


def test_b_miroir_bundle_affiche_la_commerciale(sync_env):
    """Canal bundle : l'item publie code/désignation COMMERCIAUX selon la
    politique ``bundle`` de la commerciale."""
    from test_mirror_sync_run_integration import _seed_family_and_product

    from app.domain.models import Bundle, BundleItem

    service, session, engine = sync_env
    family, category, product = _seed_family_and_product(
        session, serial="AA0001", statut="Expédié", public_token="Aaa7Qm2Lp9Rt"
    )
    commercial = CommercialReferenceRepository(session).add("PUB-T4", "Projecteur public T4")
    article = ReferenceRepository(session).add(
        category.id, "INT-52", "Désignation interne", commercial_reference_id=commercial["id"]
    )
    product.reference_id = article["id"]
    CommercialReferencePublicationRepository(session).replace_surface(
        commercial["id"],
        "bundle",
        ["product_serial", "reference_code", "reference_designation"],
        None,
    )
    bundle = Bundle(serial="BND-0001", label="CMD-001", public_token="Bdl7Qm2Lp9Rt")
    session.add(bundle)
    session.flush()
    session.add(BundleItem(bundle_id=bundle.id, product_serial="AA0001"))
    session.commit()

    assert service.run(["public_product_sheet"])["status"] == "ok"
    from sqlalchemy import text

    with engine.connect() as conn:
        raw = conn.execute(text("SELECT payload_json FROM mirror_public_bundles")).scalar()
    payload = json.loads(raw)
    (item,) = payload["items"]
    assert item["reference_code"] == "PUB-T4"
    assert item["reference_designation"] == "Projecteur public T4"
    assert "INT-52" not in raw
    assert "Désignation interne" not in raw


def test_b_miroir_rma_designation_commerciale(rma_env):
    """Portail RMA : la désignation publiée d'un produit de dossier vient de la
    COMMERCIALE (COALESCE sur la commerciale, repli libellé produit) — prouvé en
    rendant la commerciale DIFFÉRENTE de l'article après le seed."""
    from test_mirror_sync_rma_s5 import _configure, _seed_case

    from sqlalchemy import text

    service, session, engine = rma_env
    _seed_case(session)  # article REF-1 « Tete T4 CCT », commerciale copie
    # La commerciale diverge de l'article : c'est ELLE qui doit sortir.
    commercials = CommercialReferenceRepository(session)
    commercial = commercials.by_code("REF-1")
    assert commercials.update(commercial["id"], "PUB-T4", "Projecteur public T4")
    session.commit()
    _configure(session, enabled=True, fields=["product_serials", "product_designations"])

    assert service.run(["public_product_sheet"])["status"] == "ok"
    with engine.connect() as conn:
        raw = conn.execute(
            text("SELECT payload_json FROM mirror_public_rma_cases")
        ).scalar()
    assert "Projecteur public T4" in raw
    assert "Tete T4 CCT" not in raw  # la désignation ARTICLE ne sort plus


# ═════════════════════════════════════════════════════════════════════════════
# C — Interne = ARTICLE (aucun rebranchement ; non-régression v1.1.0 rejouée
#     par tests/test_fix_qc_regles_par_reference.py, INTACT)
# ═════════════════════════════════════════════════════════════════════════════


def test_c_tableaux_internes_restent_article(db_session):
    """Le résolveur des colonnes Réf/Désignation des tableaux internes
    (Produits, QC, liste logistique) lit TOUJOURS l'article."""
    _, _, article, _commercial, _ = _seed_distinct_identities(db_session)
    codes = ReferenceRepository(db_session).codes_by_ids([article["id"]])
    assert codes[article["id"]] == {
        "code": "INT-52",
        "designation": "Désignation interne",
    }


def test_c_regles_qc_et_champs_perso_restent_scopes_article(db_session):
    """Les satellites INTERNES (règles QC, champs personnalisés) restent liés à
    l'article — le dédoublement ne les a pas déplacés."""
    from app.domain.models import ProductCustomField, QualityControlRule

    _, category_id = _make_catalog(db_session)
    ref = ReferenceRepository(db_session).add(category_id, "INT-52", "Interne")
    db_session.add(
        QualityControlRule(
            reference_id=ref["id"],
            product_name="Caisson Muza",
            label="Contrôle visuel",
            sort_order=1,
        )
    )
    db_session.add(
        ProductCustomField(field_key="firmware", label="Firmware", reference_id=ref["id"])
    )
    db_session.flush()
    # La suppression de l'ARTICLE reste bloquée par SA configuration interne.
    deleted, _code, blockers = ReferenceRepository(db_session).delete_unused(ref["id"])
    assert deleted is False and blockers == 2


def test_c_scan_payload_reste_article(db_session):
    """Le payload du scan mobile (fiche produit par série) porte la référence
    ARTICLE — AUCUNE modification mobile (contrainte PO)."""
    from app.domain.repositories import ProductRepository

    _, _, article, _commercial, product = _seed_distinct_identities(db_session)
    db_session.commit()
    detail = ProductRepository(db_session).detail_by_serial("AA0001")
    assert detail["reference_id"] == article["id"]
    rows = [dict(detail)]
    from app.application.reference_labels import attach_reference_labels

    attach_reference_labels(db_session, rows)
    assert rows[0]["reference_code"] == "INT-52"
    assert rows[0]["reference_designation"] == "Désignation interne"
