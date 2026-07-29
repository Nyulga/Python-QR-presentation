"""Parcours contrôle qualité — ANO-3 (recette v1.43.0, ligne D5).

Besoin PO : « si le produit est rentré non conforme il ne doit plus être visible
dans la liste des contrôles qualité à traiter mais uniquement dans contrôles
qualité NOK » ; et « si dans contrôle NOK une nouvelle entrée est validée en
conforme, on garde la trace et le produit passe en conforme directement ».

Ce que ce fichier verrouille :

1. l'exclusion des non conformes des TROIS requêtes candidates
   (``quality_candidates`` / ``count_quality_candidates`` /
   ``quality_candidates_filtered``) ;
2. la **complémentarité** des listes : l'exclusion porte sur le STATUT, l'axe
   exact sur lequel « Contrôles non conformes » inclut — donc aucun produit
   actif ne peut sortir des deux listes à la fois et devenir invisible ;
3. la non-régression de l'écran des non conformes (que viderait une exclusion
   posée dans le helper partagé ``_quality_list_criteria``) et des listes qui
   filtrent sur ``resultat == OK`` (QC OK, fiche de fin de fab, prêt pour stock) ;
4. les deux canaux mobiles : la liste par défaut de ``/api/mobile/quality`` et
   les alertes de ``/api/mobile/dashboard`` excluent le non conforme, **mais**
   ``?sn=`` et ``?sns=`` le résolvent toujours (aucun produit inaccessible au
   mobile — c'est ce qui rend le changement sans risque côté APK) ;
5. le retour à conforme (comportement DÉJÀ en place, jamais couvert) : un
   nouveau contrôle OK sort le produit de « Non conforme » et l'historique
   conserve les DEUX passages.

Les points 1 à 4 tournent sur SQLite (lectures seules + routes). Le point 5
passe par l'upsert MySQL ``on_duplicate_key_update`` de
``QualityControlRepository.upsert`` : il tourne donc sur MariaDB réelle
(testcontainers, auto-skip si Docker absent), comme
``tests/test_qc_save_reference_bug.py``.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

import pytest

from app.domain.constants import (
    FINISHED_MANUFACTURING_STATUS,
    MANUFACTURING_SHEET_STATUS,
    NON_CONFORMING_STATUS,
    QUALITY_IN_PROGRESS_STATUS,
    QUALITY_KO,
    QUALITY_OK,
    QUALITY_PENDING,
)
from app.domain.models import Product, QualityControl
from app.domain.repositories.product import ProductRepository

# Enregistre les fixtures MariaDB (mariadb_engine) auprès de pytest — utilisées
# par le seul test de retour à conforme (§5).
pytest_plugins = ["conftest_mariadb"]


@pytest.fixture()
def repo(db_session):
    return ProductRepository(db_session)


def _add(
    session,
    serial: str,
    *,
    statut: str,
    resultat: str | None = None,
    produit: str = "Caisson Muza",
    emplacement: str | None = None,
    minutes: int = 0,
):
    """Ajoute un produit actif, et son contrôle qualité si ``resultat`` est fourni."""
    base = datetime(2026, 7, 1, 12, 0, 0, tzinfo=timezone.utc)
    session.add(
        Product(
            serial=serial,
            produit=produit,
            statut=statut,
            emplacement=emplacement,
            updated_at=base + timedelta(minutes=minutes),
        )
    )
    if resultat is not None:
        session.add(QualityControl(serial=serial, resultat=resultat))


def _serials(rows) -> list[str]:
    return sorted(row["serial"] for row in rows)


# ── 1. ANO-3 : le non conforme quitte les trois requêtes candidates ────────


def test_non_conforming_leaves_the_three_candidate_queries(db_session, repo):
    """Un produit au statut « Non conforme » sort de « à traiter » — les 3 requêtes."""
    _add(db_session, "NC0001", statut=NON_CONFORMING_STATUS, resultat=QUALITY_KO, minutes=10)
    _add(db_session, "TT0001", statut=QUALITY_IN_PROGRESS_STATUS, minutes=5)
    db_session.commit()

    assert _serials(repo.quality_candidates()) == ["TT0001"]
    assert repo.count_quality_candidates() == 1
    assert _serials(repo.quality_candidates_filtered()) == ["TT0001"]

    # …et il est bien dans l'autre écran, pas nulle part.
    assert repo.count_non_conforming() == 1
    assert _serials(repo.non_conforming_filtered()) == ["NC0001"]


def test_ko_result_with_status_reset_by_hand_stays_visible_in_pending(db_session, repo):
    """Le critère est le STATUT, jamais le résultat.

    Produit dont le contrôle est ``ko`` mais dont le statut a été remis à la main
    (correction produit, réaffectation…) : il n'est PAS dans « Contrôles non
    conformes » (qui inclut sur le statut) — il doit donc rester dans « à
    traiter ». Une exclusion posée sur ``resultat != ko`` le rendrait invisible.
    """
    _add(db_session, "DS0001", statut=FINISHED_MANUFACTURING_STATUS, resultat=QUALITY_KO)
    db_session.commit()

    assert _serials(repo.quality_candidates()) == ["DS0001"]
    assert repo.count_quality_candidates() == 1
    assert _serials(repo.quality_candidates_filtered()) == ["DS0001"]
    assert repo.count_non_conforming() == 0


# ── 2. La propriété : aucun produit actif invisible ────────────────────────


def test_complementarite_exacte_des_listes_qualite(db_session, repo):
    """Propriété : tout produit actif est dans AU MOINS une liste qualité.

    Les deux listes de travail (« à traiter » / « non conformes ») partitionnent
    les produits sans contrôle OK, sur le seul axe du statut ; les produits dont
    le contrôle est OK vivent dans la liste « Contrôles OK ». L'union des trois
    couvre donc tout, y compris les deux cas désalignés (résultat et statut qui
    ne racontent pas la même histoire).
    """
    seeded = {
        # jamais contrôlé
        "P1JAMAIS": (QUALITY_IN_PROGRESS_STATUS, None),
        # contrôle en cours (étape non terminée)
        "P2ENCOURS": (f"{QUALITY_IN_PROGRESS_STATUS} etape 2", QUALITY_PENDING),
        # contrôle OK
        "P3OK": (MANUFACTURING_SHEET_STATUS, QUALITY_OK),
        # contrôle KO, parcours normal
        "P4KO": (NON_CONFORMING_STATUS, QUALITY_KO),
        # désaligné A : résultat ko, statut remis à la main
        "P5KOSTAT": (FINISHED_MANUFACTURING_STATUS, QUALITY_KO),
        # désaligné B : statut Non conforme, contrôle OK
        "P6OKSTAT": (NON_CONFORMING_STATUS, QUALITY_OK),
    }
    for index, (serial, (statut, resultat)) in enumerate(seeded.items()):
        _add(db_session, serial, statut=statut, resultat=resultat, minutes=index)
    db_session.commit()

    pending = set(_serials(repo.quality_candidates_filtered(limit=200)))
    failed = set(_serials(repo.non_conforming_filtered(limit=200)))
    passed = set(_serials(repo.quality_passed_filtered(limit=200)))

    # Les deux listes de travail ne se recouvrent jamais…
    assert pending & failed == set()
    # …et rien ne tombe entre les mailles des trois écrans.
    assert pending | failed | passed == set(seeded)

    # Les comptages suivent les listes (les trois écrans paginent dessus).
    assert repo.count_quality_candidates() == len(pending)
    assert repo.count_non_conforming() == len(failed)
    assert repo.count_quality_passed() == len(passed)

    # Répartition attendue, écran par écran.
    assert pending == {"P1JAMAIS", "P2ENCOURS", "P5KOSTAT"}
    assert failed == {"P4KO", "P6OKSTAT"}
    assert passed == {"P3OK", "P6OKSTAT"}


# ── 3. Non-régressions ─────────────────────────────────────────────────────


def test_non_conforming_screen_is_not_emptied(db_session, repo):
    """Garde-fou : l'exclusion ne doit PAS être posée dans ``_quality_list_criteria``.

    Ce helper est partagé par toutes les listes du fichier, y compris celle des
    non conformes : l'exclusion y aurait vidé cet écran (0 ligne) tout en faisant
    passer les tests d'ANO-3. On vérifie donc l'écran lui-même, filtres compris.
    """
    _add(db_session, "NC0002", statut=NON_CONFORMING_STATUS, resultat=QUALITY_KO, minutes=2)
    _add(db_session, "NC0003", statut=NON_CONFORMING_STATUS, resultat=QUALITY_KO, minutes=1)
    _add(db_session, "TT0002", statut=QUALITY_IN_PROGRESS_STATUS)
    db_session.commit()

    assert repo.count_non_conforming() == 2
    assert _serials(repo.non_conforming_filtered()) == ["NC0002", "NC0003"]
    # …y compris avec la recherche de l'écran (mêmes critères partagés).
    assert repo.count_non_conforming("NC0003") == 1
    assert _serials(repo.non_conforming_filtered("NC0003")) == ["NC0003"]


def test_ok_lists_are_unchanged(db_session, repo):
    """Les listes qui filtrent sur ``resultat == OK`` ne bougent pas.

    Elles n'ont reçu aucune exclusion de statut : un produit au statut « Non
    conforme » mais au contrôle OK (désalignement) y reste visible, exactement
    comme avant.
    """
    _add(db_session, "OK0001", statut=MANUFACTURING_SHEET_STATUS, resultat=QUALITY_OK)
    _add(db_session, "OK0002", statut=FINISHED_MANUFACTURING_STATUS, resultat=QUALITY_OK)
    _add(db_session, "OK0003", statut=NON_CONFORMING_STATUS, resultat=QUALITY_OK)
    db_session.commit()

    assert repo.count_quality_passed() == 3
    assert _serials(repo.quality_passed_filtered()) == ["OK0001", "OK0002", "OK0003"]
    assert repo.count_manufacturing_sheet_candidates() == 1
    assert _serials(repo.manufacturing_sheet_candidates_filtered()) == ["OK0001"]
    assert repo.count_ready_for_stock() == 1
    assert _serials(repo.ready_for_stock_filtered()) == ["OK0002"]


# ── 4. Les deux canaux mobiles ─────────────────────────────────────────────


def _seed_operator(factory, username="qc_parcours", password="Sup3r-Secret-Pwd!"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role="operateur"))
        db.commit()
    finally:
        db.close()
    return username, password


def _seed_mobile_products(factory):
    db = factory()
    try:
        _add(db, "NC0004", statut=NON_CONFORMING_STATUS, resultat=QUALITY_KO, minutes=10)
        _add(db, "TT0004", statut=QUALITY_IN_PROGRESS_STATUS, minutes=5)
        db.commit()
    finally:
        db.close()


@pytest.fixture()
def mobile_client(client, sqlite_session_factory):
    """TestClient connecté en opérateur (scan.utiliser + qc.effectuer), produits amorcés."""
    username, password = _seed_operator(sqlite_session_factory)
    _seed_mobile_products(sqlite_session_factory)
    response = client.post(
        "/api/mobile/login", json={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text
    return client


def test_mobile_quality_default_list_excludes_non_conforming(mobile_client):
    """``GET /api/mobile/quality`` sans numéro : même critère que le web."""
    payload = mobile_client.get("/api/mobile/quality").json()
    serials = sorted(row["serial"] for row in payload["products"])

    assert serials == ["TT0004"]


def test_mobile_quality_sn_still_resolves_a_non_conforming_product(mobile_client):
    """…mais le scan d'un non conforme le retrouve toujours (``?sn=``).

    C'est ce qui garantit qu'aucun produit ne devient inaccessible à l'APK : la
    route ne pose le critère qualité QUE sans numéro, ``?sn=`` passant par
    ``active_by_serials``. Aucun lot Kotlin n'est donc requis.
    """
    payload = mobile_client.get("/api/mobile/quality", params={"sn": "NC0004"}).json()
    serials = [row["serial"] for row in payload["products"]]

    assert serials == ["NC0004"]


def test_mobile_quality_sns_still_resolves_a_non_conforming_product(mobile_client):
    """Idem pour le lot de numéros (``?sns=``), non conforme compris."""
    payload = mobile_client.get(
        "/api/mobile/quality", params={"sns": "NC0004,TT0004"}
    ).json()
    serials = sorted(row["serial"] for row in payload["products"])

    assert serials == ["NC0004", "TT0004"]


def test_mobile_dashboard_alerts_exclude_non_conforming(mobile_client):
    """Alertes du payload mobile (``quality_candidates(10)``) : même exclusion."""
    payload = mobile_client.get("/api/mobile/dashboard").json()
    serials = sorted(row["serial"] for row in payload["quality_alerts"])

    assert serials == ["TT0004"]


# ── 4bis. L'écran des non conformes est actionnable ────────────────────────


def test_failed_screen_offers_history_and_recontrol_links(mobile_client):
    """``/quality/failed`` : un lien Historique ET un lien de re-contrôle par ligne.

    Le re-contrôle réutilise la vue ciblée existante ``/quality?sn=`` (aucun
    nouveau chemin d'enregistrement) ; l'historique pointe la même page que les
    deux autres écrans QC.
    """
    page = mobile_client.get("/quality/failed")

    assert page.status_code == 200, page.text
    assert "/products/history?sn=NC0004" in page.text
    assert "/quality?sn=NC0004" in page.text


# ── 5. Le retour à conforme (MariaDB — upsert MySQL) ───────────────────────


@pytest.fixture()
def qc_env(mariadb_engine):
    """Scope QC isolé sur MariaDB : sous-ensemble + UNE règle bloquante + produit."""
    from sqlalchemy.orm import sessionmaker

    from app.domain.models import Category, ProductFamily, User
    from app.domain.repositories import QualityControlRuleRepository

    factory = sessionmaker(bind=mariadb_engine, autoflush=False, expire_on_commit=False)
    db = factory()
    tag = f"{random.randint(0, 999_999):06d}"
    serial = f"8{tag}"  # 7 chiffres, unique, stable après normalize_serial

    user = User(username=f"pqc_{tag}", password_hash="x", role="admin")
    family = ProductFamily(name=f"Fam {tag}")
    db.add_all([user, family])
    db.flush()
    category = Category(nom=f"SE {tag}", family_id=family.id)
    db.add(category)
    db.flush()
    rules = QualityControlRuleRepository(db)
    rules.add_rule(rules.subset_target_key(category.id), "Ctrl unique", 1, user, is_blocking=True)
    db.add(
        Product(
            serial=serial,
            produit=category.nom,
            sous_ensemble_id=category.id,
            product_family_id=family.id,
            statut=QUALITY_IN_PROGRESS_STATUS,
        )
    )
    db.commit()
    try:
        yield db, user, category, family, rules, serial
    finally:
        db.close()


def _save_one(db, user, category, serial, rule_id, value):
    from starlette.datastructures import FormData

    from app.application.qualite.enregistrer_controles import enregistrer_controles_qualite

    form = FormData(
        [
            ("serial[]", serial),
            ("produit[]", str(category.id)),
            ("quality_step[]", "1"),
            ("commentaire_qualite[]", ""),
            (f"quality_check_{serial}_{rule_id}", value),
        ]
    )
    return enregistrer_controles_qualite(db, user, form)


def test_ko_puis_ok_repasse_conforme_et_garde_les_deux_passages(qc_env):
    """KO puis nouveau contrôle OK : le produit repasse conforme, la trace reste.

    Comportement DÉJÀ porté par ``enregistrer_controles.py`` (branches KO/OK) et
    par l'historique append-only ``QualityControlHistory`` — jamais verrouillé
    par un test jusqu'ici. Aucune ligne d'enregistrement n'a été modifiée pour ce
    lot ; ce test prouve le parcours de bout en bout, listes comprises.
    """
    from app.domain.repositories import ProductRepository, QualityControlRepository

    db, user, category, family, rules, serial = qc_env
    rule_id = rules.active_for_product_ids(category.id, family.id, category.nom)[0]["id"]
    products = ProductRepository(db)

    # 1) Contrôle KO → statut « Non conforme », sortie de « à traiter ».
    _save_one(db, user, category, serial, rule_id, QUALITY_KO)
    assert products.find_active_by_serial(serial).statut == NON_CONFORMING_STATUS
    assert products.count_quality_candidates(serial) == 0
    assert _serials(products.quality_candidates_filtered(serial)) == []
    assert products.count_non_conforming(serial) == 1
    assert _serials(products.non_conforming_filtered(serial)) == [serial]

    # 2) Nouveau contrôle OK → le produit quitte « Non conforme » directement.
    _save_one(db, user, category, serial, rule_id, QUALITY_OK)
    assert products.find_active_by_serial(serial).statut == MANUFACTURING_SHEET_STATUS
    assert products.count_non_conforming(serial) == 0
    assert _serials(products.quality_passed_filtered(serial)) == [serial]

    # 3) …et l'historique conserve LES DEUX passages (plus récent en tête).
    history = QualityControlRepository(db).history_for_serial(serial)
    assert [entry["resultat"] for entry in history] == [QUALITY_OK, QUALITY_KO]
