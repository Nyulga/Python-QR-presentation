"""R-2 (lot G) : ``public_sav_enabled`` remonté dans les Réglages, sous ``reglages.systeme``.

Ce que ce fichier prouve
------------------------
1. **La règle de précédence environnement ↔ base, DANS LES DEUX SENS** : la base
   gagne dès qu'elle a été écrite (allumée comme éteinte), l'environnement ne sert
   que de valeur initiale. Deux sources de vérité sans règle écrite est un défaut
   en soi — cette règle est donc testée, pas seulement documentée.
2. **La case commande vraiment quelque chose** : le formulaire public ``/sav``
   suit la valeur EFFECTIVE, pas la variable d'environnement. Un interrupteur
   d'interface qui ne commande rien serait pire que pas d'interrupteur.
3. **Le geste d'enregistrement persiste la valeur soumise.**
4. **Un rôle sans ``reglages.systeme`` est refusé, Y COMPRIS EN SOUMISSION
   DIRECTE** — la page ne rend pas le bloc, mais un POST fabriqué à la main doit
   être refusé par le serveur, ce qui est la seule protection réelle.

⚠️ Contrainte d'environnement de test, PRÉEXISTANTE à ce lot
------------------------------------------------------------
``AppSettingRepository.set`` s'appuie sur ``ON DUPLICATE KEY UPDATE``, un
construit **MySQL** : il ne compile pas sur SQLite (vérifié :
``UnsupportedCompilationError``). Aucun test du dépôt n'écrit donc de réglage via
HTTP sur SQLite. Conséquence assumée ici :

- la règle de précédence est exercée sur le **vrai code** de lecture/écriture,
  au-dessus d'un stub clé/valeur (même patron que ``tests/test_rma_public_view_s5.py``) ;
- la lecture est en plus exercée sur une **vraie base SQLite**, en semant la ligne
  ``app_settings`` par l'ORM (ce qui, lui, fonctionne) ;
- ce que cela NE prouve pas : l'``UPSERT`` MySQL lui-même. Il est identique à celui
  déjà en service pour tous les autres réglages, et sa preuve relèverait d'un test
  d'intégration MariaDB.
"""

from __future__ import annotations

import importlib
import re

import pytest
from starlette.testclient import TestClient

from app.core.config import get_settings
from app.domain.repositories import AppSettingRepository

PASSWORD = "Sup3r-Secret-Pwd!"
SETTING_KEY = AppSettingRepository.PUBLIC_SAV_ENABLED


# =============================================================================
# 1) La règle de précédence, sur le vrai code, dans les deux sens
# =============================================================================


class _KeyValueStub:
    """Stub clé/valeur minimal : seuls ``get``/``set`` sont simulés.

    Le mixin réel (``AppSettingRepository``) est empilé par-dessus, donc la RÈGLE
    testée est bien celle de production — on ne remplace que l'accès à la base.
    """

    def __init__(self, stored: str | None = None) -> None:
        self.stored = stored
        self.writes: list[str] = []

    def get(self, key: str, default: str = "") -> str:
        assert key == SETTING_KEY, f"Clé inattendue lue : {key!r}"
        if self.stored is None or self.stored == "":
            return default
        return self.stored

    def set(self, key: str, value: str, user) -> None:  # noqa: ANN001 — signature réelle
        assert key == SETTING_KEY, f"Clé inattendue écrite : {key!r}"
        self.writes.append(value)
        self.stored = value


def _repo(stored: str | None = None) -> AppSettingRepository:
    class _Repo(AppSettingRepository):
        def __init__(self, stub: _KeyValueStub) -> None:  # pas de session
            self._stub = stub

        def get(self, key: str, default: str = "") -> str:
            return self._stub.get(key, default)

        def set(self, key: str, value: str, user) -> None:  # noqa: ANN001
            self._stub.set(key, value, user)

    repo = _Repo(_KeyValueStub(stored))
    return repo


@pytest.mark.parametrize("env", [True, False])
def test_sans_valeur_en_base_l_environnement_decide(env):
    """Installation neuve : rien en base, c'est le ``.env`` qui commande."""

    assert _repo(stored=None).public_sav_enabled(env) is env


@pytest.mark.parametrize("env", [True, False])
def test_une_valeur_vide_en_base_compte_comme_absente(env):
    """Le tri-état doit résister à une chaîne vide (base éditée à la main) :
    « vide » veut dire « jamais renseigné », pas « décoché »."""

    assert _repo(stored="").public_sav_enabled(env) is env


def test_la_base_allumee_gagne_contre_un_environnement_eteint():
    """SENS 1 : le responsable coche la case alors que le ``.env`` dit fermé."""

    assert _repo(stored="1").public_sav_enabled(False) is True


def test_la_base_eteinte_gagne_contre_un_environnement_allume():
    """SENS 2 : le responsable décoche la case alors que le ``.env`` dit ouvert.

    C'est le sens qui compte le plus : si l'environnement l'emportait ici, la case
    « décocher » serait un mensonge et la surface resterait ouverte.
    """

    assert _repo(stored="0").public_sav_enabled(True) is False


def test_l_ecriture_produit_un_tri_etat_relisible():
    """Écrire puis relire redonne la valeur écrite, quel que soit l'environnement."""

    repo = _repo(stored=None)
    repo.set_public_sav_enabled(True, None)
    assert repo.public_sav_enabled(False) is True
    repo.set_public_sav_enabled(False, None)
    assert repo.public_sav_enabled(True) is False
    # La valeur stockée reste non vide, sinon elle repasserait pour « absente ».
    assert repo._stub.writes == ["1", "0"]
    assert repo._stub.stored == "0"


def test_lecture_sur_une_vraie_base_sqlite(db_session):
    """Même règle, exercée contre une vraie table ``app_settings``.

    La ligne est semée par l'ORM : l'``UPSERT`` de ``set`` est MySQL-only (cf.
    l'avertissement en tête de fichier), sa lecture ne l'est pas.
    """

    from app.domain.models import AppSetting

    repo = AppSettingRepository(db_session)
    assert repo.public_sav_enabled(True) is True, "Aucune ligne : l'env doit décider."
    assert repo.public_sav_enabled(False) is False

    db_session.add(AppSetting(setting_key=SETTING_KEY, setting_value="1"))
    db_session.commit()
    assert repo.public_sav_enabled(False) is True, "La base allumée doit gagner."

    row = db_session.query(AppSetting).filter_by(setting_key=SETTING_KEY).one()
    row.setting_value = "0"
    db_session.commit()
    assert repo.public_sav_enabled(True) is False, "La base éteinte doit gagner."


# =============================================================================
# 2) Le geste d'enregistrement persiste bien la case soumise
# =============================================================================


class _FormStub:
    """Formulaire minimal (``get`` / ``getlist``) tel que Starlette le fournit."""

    def __init__(self, data: dict[str, str]) -> None:
        self._data = data

    def get(self, key: str, default: str = "") -> str:
        return self._data.get(key, default)

    def getlist(self, key: str) -> list[str]:
        return []


@pytest.mark.parametrize(
    "soumis,attendu",
    [({"public_sav_enabled": "1"}, True), ({}, False)],
    ids=["case cochée", "case absente du POST = décochée"],
)
def test_enregistrer_sync_miroir_persiste_l_interrupteur(monkeypatch, soumis, attendu):
    """Le cas d'usage des Réglages appelle bien ``set_public_sav_enabled``.

    Tout le reste du cas d'usage (miroir, fiche publique, journal, commit) est
    neutralisé : on prouve le CÂBLAGE de R-2, pas le comportement du miroir.
    """

    from app.application.settings import fiche_publique

    captured: list[bool] = []

    class _RepoStub:
        def __init__(self, db) -> None:  # noqa: ANN001
            pass

        def set_public_product_sheet_settings(self, *a, **k):
            return None

        def set_mirror_sync_settings(self, *a, **k):
            return {"rma_public_fields": []}

        def set_public_sav_enabled(self, value, user):  # noqa: ANN001
            captured.append(value)

    class _ServiceStub:
        def __init__(self, *a, **k) -> None:
            pass

        def clean_public_fields(self, values):
            return []

        clean_custom_field_ids = clean_public_fields
        clean_public_bundle_fields = clean_public_fields
        clean_public_delivery_note_fields = clean_public_fields

    class _LoggerStub:
        def __init__(self, db) -> None:  # noqa: ANN001
            pass

        def log(self, *a, **k):
            return None

    class _DbStub:
        def commit(self):
            return None

    monkeypatch.setattr(fiche_publique, "AppSettingRepository", _RepoStub)
    monkeypatch.setattr(fiche_publique, "MirrorSyncService", _ServiceStub)
    monkeypatch.setattr(fiche_publique, "ProductLogger", _LoggerStub)

    fiche_publique.enregistrer_sync_miroir(_DbStub(), _FormStub(soumis), None)

    assert captured == [attendu], (
        "``enregistrer_sync_miroir`` doit persister l'interrupteur soumis "
        f"(attendu {attendu}, capturé {captured})."
    )


# =============================================================================
# 3) Bout-en-bout HTTP : effet réel + refus sans ``reglages.systeme``
# =============================================================================


@pytest.fixture()
def factory(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.domain.models import Base

    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    # ``_public_feature_requires_login`` = ``require_authentication or not enabled`` :
    # tant que le verrou global est actif, la connexion est exigée QUOI QU'IL
    # ARRIVE et l'interrupteur de R-2 serait inobservable. On l'ouvre donc ici
    # pour isoler ce que R-2 gouverne réellement (cf. section 10 de docs/SAV_RMA.md).
    monkeypatch.setenv("APSYS_REQUIRE_AUTHENTICATION", "false")
    monkeypatch.setenv("APSYS_PUBLIC_SAV_ENABLED", "false")

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()
    get_settings.cache_clear()


@pytest.fixture()
def client(factory):
    from app.core.database import get_db

    main = importlib.import_module("app.main")

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(main.app, client=("127.0.0.1", 50000))
    finally:
        main.app.dependency_overrides.pop(get_db, None)


def _seed_users(factory):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        for username, role in (("sup", "superadmin"), ("adm", "admin")):
            db.add(
                User(username=username, password_hash=hash_password(PASSWORD), role=role)
            )
        db.commit()
    finally:
        db.close()


def _set_setting(factory, value: str) -> None:
    """Sème / met à jour la ligne de réglage par l'ORM (pas d'UPSERT MySQL)."""

    from app.domain.models import AppSetting

    db = factory()
    try:
        row = db.query(AppSetting).filter_by(setting_key=SETTING_KEY).one_or_none()
        if row is None:
            db.add(AppSetting(setting_key=SETTING_KEY, setting_value=value))
        else:
            row.setting_value = value
        db.commit()
    finally:
        db.close()


def _login(client, username: str) -> None:
    response = client.post(
        "/api/mobile/login", json={"username": username, "password": PASSWORD}
    )
    assert response.status_code == 200, response.text


@pytest.mark.slow
def test_le_formulaire_public_suit_la_valeur_en_base(client, factory):
    """L'environnement dit FERMÉ ; la base ouvre, puis referme. La surface suit.

    C'est la preuve que la case commande quelque chose : sans le passage par le
    repository dans ``app/web/routes/sav.py``, ce test resterait bloqué sur la
    valeur d'environnement.
    """

    # Environnement fermé, rien en base → visiteur anonyme renvoyé à l'accueil.
    ferme = client.get("/sav", follow_redirects=False)
    assert ferme.status_code in (302, 303, 307), ferme.status_code
    destination = ferme.headers["location"]
    assert destination.endswith("/") or destination.endswith("/?"), (
        f"Surface fermée : le visiteur anonyme doit être renvoyé vers l'accueil "
        f"— redirection reçue vers {destination!r}."
    )

    # La base OUVRE malgré un environnement fermé.
    _set_setting(factory, "1")
    ouvert = client.get("/sav", follow_redirects=False)
    assert ouvert.status_code == 200, (
        "La valeur en base (ouverte) doit primer sur l'environnement (fermé) — "
        f"reçu {ouvert.status_code}."
    )

    # La base REFERME : le sens qui compte le plus.
    _set_setting(factory, "0")
    referme = client.get("/sav", follow_redirects=False)
    assert referme.status_code in (302, 303, 307), (
        "La valeur en base (fermée) doit refermer la surface — "
        f"reçu {referme.status_code}."
    )


@pytest.mark.slow
def test_la_soumission_publique_suit_aussi_la_valeur_en_base(client, factory):
    """Le POST ``/sav`` est refusé en 401 quand la base a refermé la surface.

    La garde de la soumission est indépendante de celle de l'affichage : les deux
    lisent la valeur effective, et il faut le prouver sur les deux.
    """

    _set_setting(factory, "0")
    refuse = client.post("/sav", data={"serial": "X", "nom": "n"})
    assert refuse.status_code == 401, (
        f"Soumission attendue refusée (401) surface fermée — reçu {refuse.status_code}."
    )


@pytest.mark.slow
def test_un_role_sans_reglages_systeme_ne_peut_pas_ouvrir_la_page(client, factory):
    """``admin`` détient ``reglages.modifier`` mais PAS ``reglages.systeme`` au
    seed : la page qui porte l'interrupteur lui est fermée."""

    _seed_users(factory)
    _login(client, "adm")
    response = client.get("/settings/mirror-sync", follow_redirects=False)
    assert response.status_code != 200, (
        "Un rôle sans ``reglages.systeme`` ne doit pas obtenir la page des "
        f"réglages système — reçu {response.status_code}."
    )


@pytest.mark.slow
def test_un_role_sans_reglages_systeme_est_refuse_en_soumission_directe(client, factory):
    """LE point qui compte : le bloc n'est pas rendu pour ce rôle, mais un POST
    fabriqué à la main doit être refusé par le SERVEUR.

    Un contrôle qui n'existerait qu'à l'affichage ne protégerait rien : il suffit
    de forger la requête. Le CSRF est obtenu depuis une page que ce rôle peut
    légitimement ouvrir, pour que le refus prouvé soit bien celui de la
    PERMISSION et non celui du jeton.
    """

    _seed_users(factory)
    _login(client, "adm")

    page = client.get("/settings/public-product-sheet")
    assert page.status_code == 200, page.status_code
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)

    response = client.post(
        "/settings/mirror-sync",
        data={"csrf_token": token, "public_sav_enabled": "1", "enabled": "1"},
        follow_redirects=False,
    )
    assert response.status_code != 303, (
        "Un POST direct sur les réglages système par un rôle sans "
        f"``reglages.systeme`` doit être refusé — reçu {response.status_code}."
    )

    # Et surtout : RIEN n'a été écrit.
    from app.domain.models import AppSetting

    db = factory()
    try:
        assert (
            db.query(AppSetting).filter_by(setting_key=SETTING_KEY).one_or_none() is None
        ), "Le refus doit précéder toute écriture : aucune ligne ne doit exister."
    finally:
        db.close()


@pytest.mark.slow
def test_un_superadmin_ouvre_la_page_et_y_voit_l_interrupteur(client, factory):
    """Contre-épreuve du refus : le superadmin (tout par code) obtient la page,
    et l'interrupteur de R-2 y est réellement rendu — sans quoi le test de refus
    ci-dessus passerait aussi sur une page qui ne contient pas la case."""

    _seed_users(factory)
    _login(client, "sup")
    response = client.get("/settings/mirror-sync")
    assert response.status_code == 200, response.status_code
    assert 'name="public_sav_enabled"' in response.text, (
        "L'interrupteur R-2 doit être rendu dans la page des réglages système."
    )
