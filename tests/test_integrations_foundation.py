"""Tests du socle DORMANT du hub d'intégrations (v2.57.0).

Vérifie les garanties de la mission « integration-readiness » :
- toutes les intégrations sont désactivées par défaut ;
- l'adapter désactivé répond « disabled » sans secret ni activité réseau ;
- le bootstrap reste neutre dans tous les cas (aucun connecteur réel) ;
- garde d'architecture : aucune bibliothèque HTTP dans le module, aucune
  dépendance technique (fastapi/sqlalchemy/…) dans les couches pures ;
- l'application démarre avec la configuration par défaut.

Aucun mock réseau complexe : aucune bibliothèque HTTP n'est présente dans le
socle, on verrouille donc les imports (AST) et les primitives socket.
"""

from __future__ import annotations

import ast
import importlib
import inspect
import socket
from pathlib import Path

import pytest

from app.core.config import Settings
from app.integrations.application.ports.provider_status_port import ProviderStatusPort
from app.integrations.bootstrap import integration_mode, provider_status_adapter
from app.integrations.domain.enums import (
    IntegrationMode,
    IntegrationProvider,
    ProviderConnectionStatus,
)
from app.integrations.domain.exceptions import IntegrationConfigurationError
from app.integrations.infrastructure.disabled_provider_adapter import DisabledProviderAdapter

# Racine du dépôt (tests/ est au premier niveau).
_REPO_ROOT = Path(__file__).resolve().parents[1]
_INTEGRATIONS_ROOT = _REPO_ROOT / "app" / "integrations"

# Même clé factice que conftest.py (Settings exige >= 32 caractères).
_TEST_SECRET = "temporary-test-secret-key-that-is-long-enough"

# Les 7 variables introduites par le socle : on les retire de l'environnement
# pour tester les VRAIS défauts du code, pas l'état de la machine.
_INTEGRATION_ENV_VARS = (
    "APSYS_INTEGRATIONS_ENABLED",
    "APSYS_INTEGRATION_WORKER_ENABLED",
    "APSYS_INTEGRATION_GATEWAY_ENABLED",
    "APSYS_TOPBOX_ENABLED",
    "APSYS_TOPBOX_MODE",
    "APSYS_AVERY_ENABLED",
    "APSYS_AVERY_MODE",
)


def _default_settings(monkeypatch: pytest.MonkeyPatch, **overrides) -> Settings:
    """Settings sans .env ni variables d'intégration : défauts réels du code."""

    for name in _INTEGRATION_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    return Settings(_env_file=None, secret_key=_TEST_SECRET, **overrides)


# ---------------------------------------------------------------------------
# Configuration par défaut : tout est coupé.
# ---------------------------------------------------------------------------


def test_default_settings_disable_all_integrations(monkeypatch):
    settings = _default_settings(monkeypatch)

    assert settings.integrations_enabled is False
    assert settings.integration_worker_enabled is False
    assert settings.integration_gateway_enabled is False
    assert settings.topbox_enabled is False
    assert settings.topbox_mode == IntegrationMode.DISABLED.value
    assert settings.avery_enabled is False
    assert settings.avery_mode == IntegrationMode.DISABLED.value


def test_env_example_documents_integration_flags_disabled():
    """`.env.example` documente chaque drapeau, avec une valeur sûre."""

    content = (_REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    for name in _INTEGRATION_ENV_VARS:
        assert f"{name}=" in content, f"{name} manquant dans .env.example"
    assert "APSYS_INTEGRATIONS_ENABLED=false" in content
    assert "APSYS_TOPBOX_MODE=disabled" in content
    assert "APSYS_AVERY_MODE=disabled" in content


# ---------------------------------------------------------------------------
# Adapter désactivé : neutre, sans secret, sans réseau.
# ---------------------------------------------------------------------------


def test_disabled_adapter_returns_disabled_status():
    for provider in IntegrationProvider:
        adapter = DisabledProviderAdapter(provider)
        assert adapter.get_status() is ProviderConnectionStatus.DISABLED
        assert adapter.provider is provider


def test_disabled_adapter_requires_no_secret():
    """Constructible avec la seule identité du fournisseur : ni secret, ni URL,
    ni client réseau (la signature est verrouillée)."""

    params = list(inspect.signature(DisabledProviderAdapter.__init__).parameters)
    assert params == ["self", "provider"]


def test_disabled_adapter_triggers_no_network_activity(monkeypatch):
    """Toute tentative socket/DNS pendant l'usage de l'adapter ferait échouer
    le test — il n'y en a aucune."""

    def _forbidden(*_args, **_kwargs):
        raise AssertionError("Activité réseau détectée dans le socle intégrations")

    monkeypatch.setattr(socket, "socket", _forbidden)
    monkeypatch.setattr(socket, "create_connection", _forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", _forbidden)

    for provider in IntegrationProvider:
        adapter = DisabledProviderAdapter(provider)
        assert adapter.get_status() is ProviderConnectionStatus.DISABLED


# ---------------------------------------------------------------------------
# Bootstrap : sélection neutre, validation du mode.
# ---------------------------------------------------------------------------


def test_bootstrap_returns_disabled_adapter_when_integrations_disabled(monkeypatch):
    settings = _default_settings(monkeypatch)
    for provider in IntegrationProvider:
        adapter = provider_status_adapter(provider, settings)
        assert isinstance(adapter, DisabledProviderAdapter)
        # L'adapter satisfait bien le port (Ports & Adapters).
        assert isinstance(adapter, ProviderStatusPort)
        assert adapter.get_status() is ProviderConnectionStatus.DISABLED


def test_bootstrap_stays_neutral_even_if_flags_enabled(monkeypatch):
    """Garde release 1 : aucun connecteur réel n'existe, donc même des drapeaux
    activés (par erreur) ne produisent AUCUNE activité — adapter neutre."""

    settings = _default_settings(
        monkeypatch,
        integrations_enabled=True,
        topbox_enabled=True,
        avery_enabled=True,
    )
    for provider in IntegrationProvider:
        assert isinstance(provider_status_adapter(provider, settings), DisabledProviderAdapter)


def test_integration_mode_reads_and_validates_configuration(monkeypatch):
    settings = _default_settings(monkeypatch)
    assert integration_mode(IntegrationProvider.TOPBOX, settings) is IntegrationMode.DISABLED
    assert integration_mode(IntegrationProvider.AVERY, settings) is IntegrationMode.DISABLED

    settings = _default_settings(monkeypatch, topbox_mode="banane")
    with pytest.raises(IntegrationConfigurationError):
        integration_mode(IntegrationProvider.TOPBOX, settings)


# ---------------------------------------------------------------------------
# Garde d'architecture (AST) : imports interdits.
# ---------------------------------------------------------------------------

# Interdits dans TOUT le module : bibliothèques HTTP/réseau (le socle est
# dormant, aucune activité réseau ne doit même être possible).
_HTTP_FORBIDDEN = ("httpx", "requests", "aiohttp", "urllib", "urllib3", "http", "socket", "ssl")

# Interdits en plus dans les couches PURES (domain/, application/) : aucune
# dépendance technique ni de configuration — le domaine reste testable seul.
_PURE_LAYER_FORBIDDEN = _HTTP_FORBIDDEN + (
    "fastapi",
    "sqlalchemy",
    "docker",
    "pydantic",
    "app.core",
)


def _imported_modules(path: Path) -> set[str]:
    """Noms complets des modules importés par un fichier (import + from)."""

    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def _is_forbidden(module_name: str, forbidden: tuple[str, ...]) -> bool:
    return any(module_name == f or module_name.startswith(f + ".") for f in forbidden)


def test_no_http_library_anywhere_in_integrations_package():
    files = sorted(_INTEGRATIONS_ROOT.rglob("*.py"))
    assert files, "le module app/integrations doit exister"
    for path in files:
        for module_name in _imported_modules(path):
            assert not _is_forbidden(module_name, _HTTP_FORBIDDEN), (
                f"{path.relative_to(_REPO_ROOT)} importe {module_name!r} : "
                "aucune bibliothèque HTTP/réseau n'est autorisée dans le socle"
            )


def test_pure_layers_have_no_technical_dependencies():
    for layer in ("domain", "application"):
        for path in sorted((_INTEGRATIONS_ROOT / layer).rglob("*.py")):
            for module_name in _imported_modules(path):
                assert not _is_forbidden(module_name, _PURE_LAYER_FORBIDDEN), (
                    f"{path.relative_to(_REPO_ROOT)} importe {module_name!r} : "
                    f"la couche {layer} doit rester pure (ni technique, ni config)"
                )


# ---------------------------------------------------------------------------
# Démarrage de l'application avec la configuration par défaut.
# ---------------------------------------------------------------------------


def test_app_boots_with_default_integration_config(monkeypatch):
    """L'application s'importe sans qu'aucune variable APSYS_INTEGRATION*
    ne soit posée (conftest fournit seulement l'env minimal historique)."""

    for name in _INTEGRATION_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    module = importlib.import_module("app.main")
    assert hasattr(module, "app")
