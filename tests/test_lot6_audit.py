"""Tests du Lot 6 d'audit.

- **A21** : `verify_password_or_dummy` neutralise le canal temporel d'énumération
  d'utilisateurs (toujours une vérification, jamais d'exception sur compte inconnu).
- **A20** : l'endpoint `/health` n'expose plus la version applicative.

Aucune base requise : A21 est pur (Argon2 en mémoire) ; A20 utilise un
`TestClient` sans context-manager (pas de lifespan MariaDB déclenché — la
requête `/health` tombe sur la branche d'erreur sans fuite de version).
"""

from __future__ import annotations

from starlette.testclient import TestClient

from app.core.security import hash_password, verify_password_or_dummy

# ---------------------------------------------------------------------------
# A21 — anti-énumération au login
# ---------------------------------------------------------------------------


def test_verify_password_or_dummy_accepts_correct_password():
    stored = hash_password("Sup3r-Secret!!2026")
    assert verify_password_or_dummy("Sup3r-Secret!!2026", stored) is True


def test_verify_password_or_dummy_rejects_wrong_password():
    stored = hash_password("Sup3r-Secret!!2026")
    assert verify_password_or_dummy("mauvais-mot-de-passe", stored) is False


def test_verify_password_or_dummy_rejects_unknown_account_without_raising():
    # Compte inconnu : exécute un verify factice (temps comparable) puis renvoie
    # False, sans lever d'exception — sinon le 500 trahirait l'absence de compte.
    assert verify_password_or_dummy("peu importe", None) is False
    assert verify_password_or_dummy("peu importe", "") is False


# ---------------------------------------------------------------------------
# A20 — /health n'expose pas la version
# ---------------------------------------------------------------------------


def test_health_does_not_expose_version(test_env):
    import app.main as intranet_main

    # Sans `with` : pas de lifespan (donc pas d'accès MariaDB obligatoire).
    client = TestClient(intranet_main.app, client=("127.0.0.1", 50000))
    try:
        response = client.get("/health")
    finally:
        client.close()
    body = response.json()
    assert "version" not in body
    assert "status" in body
