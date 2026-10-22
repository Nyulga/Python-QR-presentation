"""Fixtures partagees pour les tests d'integration des routes.

Construit l'application FastAPI avec une base SQLite en memoire (DIP : la
dependance ``get_db`` est substituee), sans toucher a MariaDB ni au schema de
production.
"""

from __future__ import annotations

import importlib
import os
import sys

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.domain.models import Base
from app.domain.permissions import SYSTEM_ROLE_DEFAULT_PERMISSIONS

# Testcontainers : chaque conteneur MariaDB pose désormais son PROPRE timeout
# de démarrage EXPLICITE et documenté (durcissement C7 point 3 —
# ``tests/conftest_mariadb.py::start_mariadb_container``, 200 s, attend le
# message de log réel « ready for connections » plutôt que le seul statut
# Docker). ``TC_MAX_TRIES`` reste ici comme filet de sécurité GLOBAL réduit
# pour les mécanismes internes non couverts par cette stratégie explicite
# (pull d'image, reaper Ryuk...) — 60 s est très généreux pour ces cas, très
# en-deçà des >120 s de démarrage MariaDB sous charge constatés au C2 (d'où
# le passage à un timeout dédié plutôt qu'un filet global gonflé à 300 s).
os.environ.setdefault("TC_MAX_TRIES", "60")


# Durcissement C7 point 7 : séparation nette unit / integration / concurrency
# (marqueurs déclarés dans pyproject.toml). Détection AUTOMATIQUE par clôture
# transitive des fixtures : pytest calcule ``item.fixturenames`` en incluant
# TOUTES les fixtures dont dépend, même indirectement, un test — marquer les
# fixtures RACINE qui démarrent réellement un conteneur MariaDB suffit donc :
# un test qui les utilise via un fixture intermédiaire au nom différent
# (``client``, ``repo``, ``admin_client``, ``legacy_repo``...) hérite du
# marqueur sans qu'aucun fichier de test n'ait besoin d'être touché.
#
# Exception : quelques tests démarrent un conteneur DIRECTEMENT dans leur
# corps (pas via une fixture — migrations Alembic isolées) ; ceux-là portent
# leur ``@pytest.mark.integration`` explicite dans le fichier source, détecté
# ici via ``get_closest_marker`` pour ne pas leur appliquer ``unit`` en plus.
_INTEGRATION_ROOT_FIXTURES = frozenset(
    {"mariadb_engine", "mariadb_session", "legacy_url", "portal_url", "portal_engine"}
)


def pytest_collection_modifyitems(config: pytest.Config, items: list) -> None:
    for item in items:
        fixture_names = set(getattr(item, "fixturenames", ()))
        is_integration = bool(_INTEGRATION_ROOT_FIXTURES & fixture_names) or (
            item.get_closest_marker("integration") is not None
        )
        item.add_marker(pytest.mark.integration if is_integration else pytest.mark.unit)


@event.listens_for(Base.metadata, "after_create")
def _seed_system_roles_after_create(target, connection, **kw):
    """Amorce les 3 rôles système (RBAC) juste après ``create_all``, sur TOUTE base
    de test (SQLite ou MariaDB testcontainers).

    Les tests ne rejouent pas la migration 0021 (ils créent le schéma via
    ``Base.metadata.create_all``) : sans ce seed, la table ``roles`` serait vide et
    le résolveur refuserait tout aux rôles ``admin``/``operateur`` (le superadmin
    est court-circuité). On reproduit ici EXACTEMENT le seed de la migration
    (``SYSTEM_ROLE_DEFAULT_PERMISSIONS``). Idempotent (skip si déjà peuplé) et
    silencieux si la table ``roles`` n'a pas été créée par ce ``create_all``.
    """

    created = {t.name for t in (kw.get("tables") or [])}
    if "roles" not in created and "role_permissions" not in created:
        return
    if connection.execute(text("SELECT COUNT(*) FROM roles")).scalar():
        return
    for name, permissions in SYSTEM_ROLE_DEFAULT_PERMISSIONS.items():
        connection.execute(
            text("INSERT INTO roles (name, is_system) VALUES (:name, 1)"),
            {"name": name},
        )
        for permission in permissions:
            connection.execute(
                text(
                    "INSERT INTO role_permissions (role_id, permission) "
                    "SELECT id, :permission FROM roles WHERE name = :name"
                ),
                {"permission": permission, "name": name},
            )

# Posé AVANT que les tests n'importent les routes : beaucoup de modules capturent
# ``settings = get_settings()`` au niveau module (à l'import), donc une variable
# posée seulement dans un fixture arriverait trop tard. Les surfaces publiques
# sont *fermées par défaut* en prod (F1) ; on les active ici pour les tests qui
# les exercent. ``setdefault`` n'écrase jamais un réglage explicite (CI, test ciblé).
os.environ.setdefault("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
os.environ.setdefault("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
os.environ.setdefault("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
# Baseline de test = posture *ouverte* (l'historique des tests la suppose) : auth
# non requise globalement et surfaces publiques actives. La prod reste *fermée*
# par défaut (F1) ; ce sont les tests ciblés qui re-restreignent au besoin.
os.environ.setdefault("APSYS_REQUIRE_AUTHENTICATION", "false")
os.environ.setdefault("APSYS_PUBLIC_QR_ENABLED", "true")
os.environ.setdefault("APSYS_PUBLIC_SAV_ENABLED", "true")


@pytest.fixture()
def test_env(monkeypatch):
    """Variables d'environnement minimales pour instancier l'application."""

    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _fresh_login_guard(monkeypatch):
    """Repart d'un rate-limit de connexion vierge pour chaque test.

    Les modules d'authentification instancient ``_login_guard`` au niveau du
    module : sa fenêtre glissante (en mémoire de process) est donc partagée par
    toute la suite. ``allow()`` étant appelé avant la vérification des
    identifiants, les logins réussis comptent aussi — au-delà de
    ``login_ip_attempts_per_window`` connexions en 300 s depuis l'IP unique du
    TestClient, les tests suivants recevaient un 429 inattendu. On substitue
    donc un guard neuf aux mêmes seuils que la production (monkeypatch le
    restaure après chaque test) ; le comportement de production est inchangé.

    Ordre pytest : les fixtures autouse s'exécutent avant les fixtures
    explicites de même portée, donc ``tight_guard`` (test_login_ratelimit)
    garde le dernier mot dans ses tests.
    """

    from app.core.login_rate_guard import LoginRateGuard

    for module_name in ("app.api.routes.auth", "app.web.routes.auth"):
        module = sys.modules.get(module_name)
        if module is None:
            # Module jamais importé par ce test : aucun état à purger.
            continue
        guard = LoginRateGuard(
            ip_max=module.settings.login_ip_attempts_per_window,
            user_max=module.settings.login_attempts_per_window,
            window_seconds=module.settings.login_window_seconds,
        )
        monkeypatch.setattr(module, "_login_guard", guard)


@pytest.fixture()
def sqlite_session_factory():
    """Base SQLite en memoire avec le schema des modeles SQLAlchemy."""

    from app.domain.models import Base

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    yield factory
    engine.dispose()


@pytest.fixture()
def client(test_env, sqlite_session_factory):
    """TestClient branche sur la base SQLite via l'override de ``get_db``."""

    from starlette.testclient import TestClient

    from app.core.database import get_db

    main = importlib.import_module("app.main")

    def override_get_db():
        db = sqlite_session_factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(main.app, client=("127.0.0.1", 50000)) as test_client:
            yield test_client
    finally:
        main.app.dependency_overrides.pop(get_db, None)


@pytest.fixture()
def db_session(sqlite_session_factory):
    session = sqlite_session_factory()
    yield session
    session.close()


def commercial_ref_id(db, code: str, designation: str = "") -> int:
    """Id d'une référence COMMERCIALE au ``code`` donné (créée si absente).

    v1.2.0 : ``product_references.commercial_reference_id`` est NOT NULL — les
    tests qui construisent ``Reference(...)`` directement (sans passer par
    ``ReferenceRepository.add``, qui auto-crée la commerciale) fournissent le
    lien via cette aide partagée. Réutilise une commerciale existante au même
    code (unicité du catalogue commercial).
    """
    from sqlalchemy import select

    from app.domain.models import CommercialReference

    existing = db.scalar(
        select(CommercialReference).where(CommercialReference.code == str(code))
    )
    if existing is not None:
        return int(existing.id)
    commercial = CommercialReference(code=str(code), designation=str(designation or ""))
    db.add(commercial)
    db.flush()
    return int(commercial.id)
