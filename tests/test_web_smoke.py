"""Smoke test de la page d'accueil (formulaire de connexion, utilisateur anonyme)."""


def test_home_page_renders_login_form(client):
    """La page d'accueil rend le formulaire de connexion pour un anonyme.

    Le rendu charge le message d'accueil depuis les réglages (cf. ``home.py``),
    donc le test s'appuie sur la base SQLite de test (fixture ``client``) plutôt
    que sur la base de production.
    """

    response = client.get("/")

    assert response.status_code == 200
    assert "Connexion" in response.text
