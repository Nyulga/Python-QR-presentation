"""Intégrité de la série au changement de type produit (ANO-4, recette v1.43.0).

Le défaut constaté : changer le type produit d'une série déjà passée en fin de
fabrication effaçait son contrôle qualité MAIS laissait ``statut`` /
``emplacement`` intacts — la série restait « Produit fabriqué » / « Stock »,
donc **expédiable avec un contrôle qualité invalidé**.

Règle appliquée (décision PO 2026-07-28) :
- série encore dans l'entreprise (statut AMONT d'``Expédié``) → changement
  autorisé, mais la série retombe **d'un bloc** : QC effacé, statut ramené à
  « Contrôle qualité en cours », emplacement vidé, fiche de fin de fabrication
  détachée (jamais supprimée), le tout journalisé ;
- série sortie de l'entreprise (``PUBLIC_MIRROR_STATUSES``, donc une fiche
  publique existe déjà chez le client) → changement **refusé**.

⚠️ ``persist`` passe par ``INSERT … ON DUPLICATE KEY UPDATE`` (dialecte MySQL) :
ces tests tournent contre une **vraie MariaDB** (testcontainers) — un vert
SQLite ne prouverait rien. Auto-skip sans Docker (cf. conftest_mariadb.py).
"""

from __future__ import annotations

import importlib
import json
import uuid

import pytest
from sqlalchemy import select

from app.domain.constants import (
    FINISHED_MANUFACTURING_STATUS,
    MANUFACTURING_SHEET_STATUS,
    NON_CONFORMING_STATUS,
    PUBLIC_MIRROR_STATUSES,
    QUALITY_IN_PROGRESS_STATUS,
    QUALITY_OK,
    QUALITY_PENDING,
    STOCK_LOCATION,
    UNASSIGNED_PRODUCT,
)
from app.domain.models import ManufacturingSheet, Product, ProductLog, QualityControl, User
from app.domain.product_save import (
    ProductChangeRefusedError,
    ProductSaveCommand,
    ProductSaveService,
    ProductStockTransitionError,
)
from app.domain.repositories import ProductRepository

pytest_plugins = ["conftest_mariadb"]

ANCIEN_PRODUIT = "Tete T4"
NOUVEAU_PRODUIT = "Caisson Muza"


@pytest.fixture()
def user(mariadb_session):
    # Le conteneur MariaDB est partagé et ``persist`` commit : username unique.
    utilisateur = User(username=f"ano4-{uuid.uuid4().hex[:8]}", password_hash="x", role="admin")
    mariadb_session.add(utilisateur)
    mariadb_session.commit()
    return utilisateur


def _serial() -> str:
    return f"ANO4-{uuid.uuid4().hex[:8].upper()}"


def _seed(
    session,
    *,
    serial: str,
    statut: str,
    emplacement: str | None = None,
    produit: str = ANCIEN_PRODUIT,
    quality: str = QUALITY_OK,
) -> None:
    """Série affectée, avec son contrôle qualité, dans l'état demandé."""
    session.add(
        Product(
            serial=serial,
            produit=produit,
            statut=statut,
            emplacement=emplacement,
            date_fab="2026-06-01",
            ordre_fabrication="OF-4242",
        )
    )
    if quality:
        session.add(
            QualityControl(
                serial=serial,
                resultat=quality,
                controle_visuel=quality,
                controle_fonctionnel=quality,
                controle_etiquette=quality,
                completed_steps=3,
                total_steps=3,
            )
        )
    session.commit()


def _command(user, serial: str, **overrides) -> ProductSaveCommand:
    """Commande telle que les DEUX routes la construisent : elles renvoient les
    valeurs courantes du formulaire — c'est précisément ce qui laissait la série
    en « Produit fabriqué » / « Stock » après l'effacement du QC."""
    params = {
        "serial": serial,
        "product_name": NOUVEAU_PRODUIT,
        "product_category_id": None,
        "product_family_id": None,
        "status_value": FINISHED_MANUFACTURING_STATUS,
        "emplacement_value": STOCK_LOCATION,
        "client_value": "",
        "date_fab_value": "2026-06-01",
        "ordre_fabrication_value": "OF-4242",
        "commentaire": "",
        "is_admin": True,
        "user": user,
        "custom_form_values": {},
    }
    params.update(overrides)
    return ProductSaveCommand(**params)


def _product(session, serial: str) -> Product:
    return session.scalar(select(Product).where(Product.serial == serial))


def _quality(session, serial: str) -> QualityControl:
    return session.scalar(select(QualityControl).where(QualityControl.serial == serial))


def _actions(session, serial: str) -> list[str]:
    return list(
        session.scalars(
            select(ProductLog.action).where(ProductLog.serial == serial).order_by(ProductLog.id)
        ).all()
    )


def _log(session, serial: str, action: str) -> ProductLog:
    return session.scalar(
        select(ProductLog)
        .where(ProductLog.serial == serial, ProductLog.action == action)
        .order_by(ProductLog.id.desc())
    )


# ─────────────────────────── Le scénario de la recette ───────────────────────


def test_scenario_recette_la_serie_retombe_et_sort_de_la_logistique(mariadb_session, user):
    """LA preuve de la correction : ligne E4 de la recette v1.43.0.

    Série en « Produit fabriqué » / « Stock » (donc listée en logistique, prête à
    expédier) ; on change son type produit ⇒ QC effacé **et** statut/emplacement
    rétrogradés ⇒ elle n'apparaît plus comme expédiable.
    """
    serial = _serial()
    _seed(mariadb_session, serial=serial, statut=FINISHED_MANUFACTURING_STATUS, emplacement=STOCK_LOCATION)
    products = ProductRepository(mariadb_session)
    assert serial in [row["serial"] for row in products.stock_list(search=serial)], (
        "préalable du test : la série doit d'abord être expédiable"
    )

    ProductSaveService(mariadb_session).persist(_command(user, serial))

    produit = _product(mariadb_session, serial)
    assert produit.produit == NOUVEAU_PRODUIT
    assert produit.statut == QUALITY_IN_PROGRESS_STATUS
    assert produit.emplacement is None
    assert _quality(mariadb_session, serial).resultat == QUALITY_PENDING
    # Le double état a disparu : plus rien à expédier.
    assert products.stock_list(search=serial) == []
    assert products.count_stock(search=serial) == 0


def test_la_fenetre_entre_la_garde_et_l_invalidation_est_fermee(mariadb_session, user):
    """La garde de mise en stock laisse passer (elle lit le QC encore valide,
    depuis la route, AVANT ``persist``) — et pourtant la série ne finit PAS en
    stock : la décision est prise dans ``persist``, qu'aucun canal ne contourne."""
    serial = _serial()
    _seed(mariadb_session, serial=serial, statut=FINISHED_MANUFACTURING_STATUS)
    service = ProductSaveService(mariadb_session)

    # Ce que fait la route : garde d'abord, sauvegarde ensuite.
    statut_apres_garde = service.resolve_stock_transition(
        serial=serial,
        product_name=NOUVEAU_PRODUIT,
        status_value=FINISHED_MANUFACTURING_STATUS,
        emplacement_input=STOCK_LOCATION,
        product_category_id=None,
        product_family_id=None,
        date_fab_value="2026-06-01",
        ordre_fabrication_value="OF-4242",
        old=_product(mariadb_session, serial),
    )
    assert statut_apres_garde == FINISHED_MANUFACTURING_STATUS  # la garde a bien laissé passer

    service.persist(
        _command(user, serial, status_value=statut_apres_garde, emplacement_value=STOCK_LOCATION)
    )

    produit = _product(mariadb_session, serial)
    assert produit.statut == QUALITY_IN_PROGRESS_STATUS
    assert produit.emplacement is None


# ──────────────────────────────── Refus en aval ──────────────────────────────


@pytest.mark.parametrize("statut", PUBLIC_MIRROR_STATUSES)
def test_changement_refuse_sur_une_serie_sortie_de_l_entreprise(mariadb_session, user, statut):
    """Les six statuts publiés au miroir public : changement refusé, série intacte."""
    serial = _serial()
    _seed(mariadb_session, serial=serial, statut=statut, emplacement="Client")

    with pytest.raises(ProductChangeRefusedError) as refus:
        ProductSaveService(mariadb_session).persist(_command(user, serial))

    assert statut in refus.value.message
    assert "nouveau numero de serie" in refus.value.message.lower()
    # Rien n'a bougé : ni le produit, ni le statut, ni le contrôle qualité.
    produit = _product(mariadb_session, serial)
    assert produit.produit == ANCIEN_PRODUIT
    assert produit.statut == statut
    assert _quality(mariadb_session, serial).resultat == QUALITY_OK


def test_le_refus_se_presente_comme_les_refus_existants(mariadb_session, user):
    """Contrat mobile inchangé : l'APK 1.2.1 attrape ``ProductStockTransitionError``
    (traduite en ``ApiError`` 409 par la route) — aucun format nouveau."""
    serial = _serial()
    _seed(mariadb_session, serial=serial, statut="Expédié")

    with pytest.raises(ProductStockTransitionError):
        ProductSaveService(mariadb_session).persist(_command(user, serial))


# ─────────────────────────────── Autorisé en amont ───────────────────────────


@pytest.mark.parametrize(
    "statut",
    [
        QUALITY_IN_PROGRESS_STATUS,
        MANUFACTURING_SHEET_STATUS,
        FINISHED_MANUFACTURING_STATUS,
        NON_CONFORMING_STATUS,
        "Contrôle OK",
        "À vérifier",
    ],
)
def test_changement_autorise_et_retrograde_en_amont(mariadb_session, user, statut):
    serial = _serial()
    _seed(mariadb_session, serial=serial, statut=statut, emplacement=STOCK_LOCATION)

    ProductSaveService(mariadb_session).persist(_command(user, serial))

    produit = _product(mariadb_session, serial)
    assert produit.produit == NOUVEAU_PRODUIT
    assert produit.statut == QUALITY_IN_PROGRESS_STATUS
    assert produit.emplacement is None


# ─────────────────────────────── Pas de faux positif ─────────────────────────


def test_modifier_un_autre_champ_ne_retrograde_rien(mariadb_session, user):
    """La régression la plus probable de ce lot : toute sauvegarde produit passe
    par ``persist``. Sans changement de type produit ⇒ AUCUNE rétrogradation."""
    serial = _serial()
    _seed(mariadb_session, serial=serial, statut=FINISHED_MANUFACTURING_STATUS, emplacement=STOCK_LOCATION)

    ProductSaveService(mariadb_session).persist(
        _command(
            user,
            serial,
            product_name=ANCIEN_PRODUIT,  # inchangé
            client_value="Client Nord",
            commentaire="RAS",
            date_fab_value="2026-06-02",
        )
    )

    produit = _product(mariadb_session, serial)
    assert produit.statut == FINISHED_MANUFACTURING_STATUS
    assert produit.emplacement == STOCK_LOCATION
    assert produit.client == "Client Nord"
    assert _quality(mariadb_session, serial).resultat == QUALITY_OK
    assert "produit_change_retrograde" not in _actions(mariadb_session, serial)
    # La série reste expédiable : le parcours normal n'est pas touché.
    assert ProductRepository(mariadb_session).count_stock(search=serial) == 1


def test_un_produit_expedie_reste_modifiable_sans_changer_son_type(mariadb_session, user):
    """Corollaire côté aval : on ne refuse QUE le changement de type produit, pas
    l'édition d'une machine livrée (commentaire, client, facturation…)."""
    serial = _serial()
    _seed(mariadb_session, serial=serial, statut="Expédié", emplacement="Client")

    ProductSaveService(mariadb_session).persist(
        # La route renvoie les valeurs courantes de la série : c'est bien une
        # édition, pas une transition de statut.
        _command(
            user,
            serial,
            product_name=ANCIEN_PRODUIT,
            status_value="Expédié",
            emplacement_value="Client",
            commentaire="Retour client",
        )
    )

    produit = _product(mariadb_session, serial)
    assert produit.statut == "Expédié"
    assert produit.commentaire == "Retour client"


def test_premiere_affectation_non_traitee_comme_une_retrogradation(mariadb_session, user):
    """Une série NON AFFECTÉE qui reçoit son produit n'est pas « rétrogradée » :
    elle est affectée. Le reset QC historique, lui, reste en place."""
    serial = _serial()
    _seed(
        mariadb_session,
        serial=serial,
        statut=QUALITY_IN_PROGRESS_STATUS,
        produit=UNASSIGNED_PRODUCT,
    )

    result = ProductSaveService(mariadb_session).persist(
        _command(user, serial, status_value=QUALITY_IN_PROGRESS_STATUS, emplacement_value="")
    )

    assert result.action == "assigned"
    assert _quality(mariadb_session, serial).resultat == QUALITY_PENDING
    assert "produit_change_retrograde" not in _actions(mariadb_session, serial)


# ─────────────────────────── Fiche de fin de fabrication ─────────────────────


def test_fiche_fin_fabrication_detachee_mais_conservee_et_identique(mariadb_session, user):
    """La fiche FAB est un document figé et opposable pour l'ANCIEN produit :
    elle n'est ni modifiée ni supprimée. Aucune clé étrangère ne la relie à la
    série (le lien vit dans son snapshot) : le « détachement » est donc consigné
    au journal, avec le numéro de fiche pour la retrouver."""
    serial = _serial()
    _seed(mariadb_session, serial=serial, statut=FINISHED_MANUFACTURING_STATUS, emplacement=STOCK_LOCATION)
    fiche_serial = f"FAB{uuid.uuid4().hex[:6].upper()}"
    rows_json = json.dumps(
        {
            "fields": [],
            "rows": [
                {"serial": serial, "sous_ensemble": ANCIEN_PRODUIT, "ordre_fabrication": "OF-4242"},
                {"serial": f"{serial}0", "sous_ensemble": ANCIEN_PRODUIT},  # piège au LIKE
            ],
        },
        ensure_ascii=False,
    )
    mariadb_session.add(
        ManufacturingSheet(
            serial=fiche_serial,
            ordre_fabrication="OF-4242",
            date_fab="2026-06-01",
            product_count=2,
            rows_json=rows_json,
        )
    )
    mariadb_session.commit()

    ProductSaveService(mariadb_session).persist(_command(user, serial))

    fiche = mariadb_session.scalar(
        select(ManufacturingSheet).where(ManufacturingSheet.serial == fiche_serial)
    )
    assert fiche is not None, "la fiche ne doit JAMAIS être supprimée"
    assert fiche.rows_json == rows_json, "la fiche est figée : son contenu ne change pas"

    trace = _log(mariadb_session, serial, "produit_change_retrograde")
    assert fiche_serial in trace.ancienne_valeur
    assert "detachees" in trace.nouvelle_valeur


def test_recherche_de_fiche_par_serie_ne_confond_pas_deux_numeros(mariadb_session):
    """``AA0001`` ne doit pas remonter la fiche de ``AA00010`` (pré-filtre LIKE
    + égalité exacte ligne à ligne)."""
    from app.domain.repositories import ManufacturingSheetRepository

    base = _serial()
    fiche_serial = f"FAB{uuid.uuid4().hex[:6].upper()}"
    mariadb_session.add(
        ManufacturingSheet(
            serial=fiche_serial,
            product_count=1,
            rows_json=json.dumps({"fields": [], "rows": [{"serial": f"{base}0"}]}),
        )
    )
    mariadb_session.commit()

    repo = ManufacturingSheetRepository(mariadb_session)
    assert repo.sheet_serials_for_product(base) == []
    assert repo.sheet_serials_for_product(f"{base}0") == [fiche_serial]


# ────────────────────────────── Journalisation ───────────────────────────────


def test_la_retrogradation_est_journalisee_lisiblement(mariadb_session, user):
    serial = _serial()
    _seed(mariadb_session, serial=serial, statut=FINISHED_MANUFACTURING_STATUS, emplacement=STOCK_LOCATION)

    ProductSaveService(mariadb_session).persist(_command(user, serial))

    trace = _log(mariadb_session, serial, "produit_change_retrograde")
    assert trace is not None
    avant = json.loads(trace.ancienne_valeur)
    apres = json.loads(trace.nouvelle_valeur)
    assert avant["produit"] == ANCIEN_PRODUIT
    assert avant["statut"] == FINISHED_MANUFACTURING_STATUS
    assert avant["emplacement"] == STOCK_LOCATION
    assert apres["produit"] == NOUVEAU_PRODUIT
    assert apres["statut"] == QUALITY_IN_PROGRESS_STATUS
    assert apres["emplacement"] is None
    assert "controle qualite" in apres["motif"].lower()


def test_le_refus_est_journalise_et_survit_a_la_transaction_annulee(mariadb_session, user):
    """Le refus annule la sauvegarde — mais la tentative de réécrire l'identité
    d'une machine livrée reste tracée : le cas d'usage journalise et commit CE
    seul enregistrement (couche application, qui porte la transaction)."""
    from app.application.product import enregistrer_produit

    serial = _serial()
    _seed(mariadb_session, serial=serial, statut="Expédié", emplacement="Client")

    with pytest.raises(ProductChangeRefusedError):
        enregistrer_produit(mariadb_session, _command(user, serial))

    mariadb_session.rollback()  # prouve que la trace est bien COMMITÉE, pas en attente
    trace = _log(mariadb_session, serial, "produit_change_refuse")
    assert trace is not None
    assert json.loads(trace.nouvelle_valeur)["produit_demande"] == NOUVEAU_PRODUIT
    assert _product(mariadb_session, serial).produit == ANCIEN_PRODUIT


# ───────────────────────────── Les deux canaux ───────────────────────────────


@pytest.fixture()
def mariadb_client(test_env, mariadb_engine, monkeypatch):
    """TestClient branché sur MariaDB (cf. tests/test_mobile_quality_save_mariadb.py)."""
    from sqlalchemy.orm import sessionmaker
    from starlette.testclient import TestClient

    from app.core.database import get_db
    from app.core.login_rate_guard import LoginRateGuard

    api_auth = importlib.import_module("app.api.routes.auth")
    monkeypatch.setattr(
        api_auth, "_login_guard", LoginRateGuard(ip_max=1000, user_max=1000, window_seconds=300)
    )
    factory = sessionmaker(bind=mariadb_engine, autoflush=False, expire_on_commit=False)
    main = importlib.import_module("app.main")

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    client = TestClient(main.app, client=("127.0.0.1", 50000))
    try:
        yield client, factory
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        client.close()


def _seed_compte(factory, role: str = "admin") -> tuple[str, str]:
    from app.core.security import hash_password

    username, password = f"ano4-{uuid.uuid4().hex[:8]}", "Sup3r-Secret-Pwd!"
    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role=role))
        db.commit()
    finally:
        db.close()
    return username, password


def _seed_serie(factory, serial: str, statut: str, emplacement: str | None = None) -> None:
    db = factory()
    try:
        _seed(db, serial=serial, statut=statut, emplacement=emplacement)
    finally:
        db.close()


def _statut_en_base(factory, serial: str) -> tuple[str, str | None, str]:
    db = factory()
    try:
        produit = _product(db, serial)
        return produit.produit, produit.emplacement, produit.statut
    finally:
        db.close()


def test_canal_mobile_refuse_une_serie_expediee_et_retrograde_en_amont(mariadb_client):
    """API mobile : refus en 409 (format existant), rétrogradation en amont."""
    client, factory = mariadb_client
    username, password = _seed_compte(factory)
    login = client.post("/api/mobile/login", json={"username": username, "password": password})
    assert login.status_code == 200
    csrf = login.json()["csrf_token"]

    expedie, amont = _serial(), _serial()
    _seed_serie(factory, expedie, "Expédié", "Client")
    _seed_serie(factory, amont, FINISHED_MANUFACTURING_STATUS, STOCK_LOCATION)

    refus = client.post(
        "/api/mobile/product/save",
        json={"csrf_token": csrf, "serial": expedie, "produit": NOUVEAU_PRODUIT},
    )
    assert refus.status_code == 409
    # Payload d'erreur historique ``{"error": ...}`` : l'APK 1.2.1 le sait déjà lire.
    assert "Expédié" in refus.json()["error"]
    assert _statut_en_base(factory, expedie) == (ANCIEN_PRODUIT, "Client", "Expédié")
    # La trace du refus est écrite par la vraie session applicative, pas seulement
    # par une session de test : c'est ce chemin-là qui fait rollback puis commit.
    db = factory()
    try:
        assert _log(db, expedie, "produit_change_refuse") is not None
    finally:
        db.close()

    accepte = client.post(
        "/api/mobile/product/save",
        json={"csrf_token": csrf, "serial": amont, "produit": NOUVEAU_PRODUIT},
    )
    assert accepte.status_code == 200
    assert _statut_en_base(factory, amont) == (
        NOUVEAU_PRODUIT,
        None,
        QUALITY_IN_PROGRESS_STATUS,
    )


@pytest.mark.slow
def test_canal_web_refuse_une_serie_expediee_et_retrograde_en_amont(mariadb_client):
    """Fiche web : même verdict, traduit en message sur la redirection."""
    import re

    client, factory = mariadb_client
    username, password = _seed_compte(factory)

    accueil = client.get("/")
    csrf = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', accueil.text).group(1)
    login = client.post(
        "/login",
        data={"username": username, "password": password, "csrf_token": csrf},
        follow_redirects=False,
    )
    assert login.status_code == 303
    csrf = re.search(
        r'name="csrf_token"[^>]*value="([^"]+)"', client.get("/admin").text
    ).group(1)

    expedie, amont = _serial(), _serial()
    _seed_serie(factory, expedie, "Expédié", "Client")
    _seed_serie(factory, amont, FINISHED_MANUFACTURING_STATUS, STOCK_LOCATION)

    refus = client.post(
        "/admin/save",
        data={"csrf_token": csrf, "serial": expedie, "produit_select": NOUVEAU_PRODUIT},
        follow_redirects=False,
    )
    assert refus.status_code == 303
    assert "refuse" in refus.headers["location"].lower()
    assert _statut_en_base(factory, expedie) == (ANCIEN_PRODUIT, "Client", "Expédié")

    accepte = client.post(
        "/admin/save",
        data={"csrf_token": csrf, "serial": amont, "produit_select": NOUVEAU_PRODUIT},
        follow_redirects=False,
    )
    assert accepte.status_code == 303
    assert _statut_en_base(factory, amont) == (
        NOUVEAU_PRODUIT,
        None,
        QUALITY_IN_PROGRESS_STATUS,
    )
