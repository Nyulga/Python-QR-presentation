"""Tests d'acceptation s17 — double soumission des formulaires de l'intranet (ticket #99).

La règle vit dans le JavaScript (``app/static/js/app.js`` et ``live-forms.js``) :
aucun test Python ne l'exécute. Chaque test charge donc les VRAIS fichiers JS
dans Chromium (Playwright), sur une page HTML minimale servie par ``page.route``
depuis une origine fictive (ADR 001). Pas de serveur ni de base.

Les POST sont interceptés et comptés. Un POST est RETENU (pas de réponse) tant
que le test ne le libère pas : le second clic arrive donc PENDANT l'envoi,
sinon le test serait vert sans aucun verrou.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable

import pytest
from playwright import sync_api

pytestmark = pytest.mark.browser

ORIGINE = "http://intranet.test"
JS_DIR = Path(__file__).resolve().parents[1] / "app" / "static" / "js"
SCRIPTS = ("app.js", "live-forms.js")


class ServeurFictif:
    """Sert la page du test et les vrais JS ; compte et retient les POST."""

    def __init__(self) -> None:
        self.html = ""
        # "retenir" : le POST reste sans réponse (envoi en cours) ; "abandonner" :
        # échec réseau (connexion coupée) ; un entier : code HTTP renvoyé immédiatement.
        self.reponse_post: str | int = "retenir"
        self.posts: list[dict[str, Any]] = []
        self.retenus: list[Any] = []

    def gerer(self, route: Any) -> None:
        requete = route.request
        if requete.method == "POST":
            self.posts.append({"url": requete.url, "corps": requete.post_data or ""})
            if self.reponse_post == "retenir":
                self.retenus.append(route)
                return
            if self.reponse_post == "abandonner":
                route.abort("connectionfailed")
                return
            route.fulfill(
                status=int(self.reponse_post),
                content_type="text/html; charset=utf-8",
                body="<p>erreur serveur</p>",
            )
            return
        nom = requete.url.rsplit("/", 1)[-1].split("?", 1)[0]
        if nom in SCRIPTS:
            route.fulfill(
                status=200,
                content_type="application/javascript; charset=utf-8",
                body=(JS_DIR / nom).read_text(encoding="utf-8"),
            )
            return
        route.fulfill(status=200, content_type="text/html; charset=utf-8", body=self.html)


def _page_html(corps: str) -> str:
    scripts = "".join(f'<script src="/static/js/{nom}"></script>' for nom in SCRIPTS)
    return (
        '<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>t</title></head>'
        f"<body>{corps}{scripts}</body></html>"
    )


def _attendre(page: Any, condition: Callable[[], bool], delai_s: float = 5.0) -> None:
    """Laisse tourner Playwright (gestionnaires de route compris) jusqu'à la condition."""
    fin = time.monotonic() + delai_s
    while not condition() and time.monotonic() < fin:
        page.wait_for_timeout(50)


def _cliquer_pendant_envoi(page: Any, centre: tuple[float, float]) -> None:
    """Clic souris brut aux coordonnées du bouton, relevées avant le premier envoi.

    Pendant une navigation POST retenue, Playwright ne résout plus les locators
    (il attend la navigation) : le second clic passe donc par la souris, comme
    l'utilisateur, sans attendre quoi que ce soit.
    """
    page.mouse.click(*centre)


def _centre(page: Any, testid: str) -> tuple[float, float]:
    boite = page.get_by_test_id(testid).bounding_box()
    assert boite is not None
    return boite["x"] + boite["width"] / 2, boite["y"] + boite["height"] / 2


@pytest.fixture()
def navigateur() -> Any:
    with sync_api.sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture()
def banc(navigateur: Any) -> Any:
    """Page Chromium routée sur le serveur fictif ; libère les POST retenus à la fin."""
    serveur = ServeurFictif()
    context = navigateur.new_context()
    page = context.new_page()
    page.route(f"{ORIGINE}/**", serveur.gerer)

    def ouvrir(corps: str) -> Any:
        serveur.html = _page_html(corps)
        page.goto(f"{ORIGINE}/page")
        return page

    yield serveur, ouvrir
    for route in serveur.retenus:
        # Nettoyage seulement : une requête abandonnée par le navigateur ne peut
        # plus recevoir de réponse. Aucune assertion ne dépend de ce bloc.
        try:
            route.abort()
        except Exception:  # noqa: BLE001
            pass
    context.close()


def test_ac1_double_clic_post_une_seule_requete(banc: Any) -> None:
    """AC1 — Pendant l'envoi d'un formulaire POST, un second clic ou une seconde validation
    n'émet pas de seconde requête."""
    serveur, ouvrir = banc
    page = ouvrir(
        '<form method="post" action="/enregistrer" data-testid="formulaire">'
        '<input type="text" name="nom" value="A" data-testid="champ">'
        '<button type="submit" data-testid="envoyer">Envoyer</button>'
        "</form>"
    )

    centre = _centre(page, "envoyer")
    page.get_by_test_id("champ").press("Enter", no_wait_after=True)
    _attendre(page, lambda: len(serveur.posts) >= 1)
    assert len(serveur.posts) == 1, "le premier envoi doit être parti (et retenu)"

    # Envoi en cours (réponse retenue) : seconde validation au clavier, puis clic.
    page.keyboard.press("Enter")
    _cliquer_pendant_envoi(page, centre)
    _attendre(page, lambda: len(serveur.posts) >= 2, delai_s=1.0)

    assert len(serveur.posts) == 1


def test_ac2_echec_data_live_sans_resoumission_et_message(banc: Any) -> None:
    """AC2 — Un formulaire data-live en échec (réseau ou HTTP) n'est pas renvoyé
    automatiquement : un message d'échec s'affiche et le formulaire redevient utilisable."""
    serveur, ouvrir = banc
    page = ouvrir(
        '<div data-live-region data-testid="region">'
        '<form method="post" action="/clients" data-live data-testid="formulaire">'
        '<input type="text" name="nom" value="Client A">'
        '<button type="submit" data-testid="envoyer">Ajouter</button>'
        "</form></div>"
    )
    alerte = page.get_by_test_id("region").get_by_role("alert")

    # 1) Échec réseau : la connexion est coupée.
    serveur.reponse_post = "abandonner"
    page.get_by_test_id("envoyer").click(no_wait_after=True)
    _attendre(page, lambda: len(serveur.posts) >= 1)
    # Laisse au repli éventuel le temps de renvoyer le formulaire.
    _attendre(page, lambda: len(serveur.posts) >= 2, delai_s=1.5)

    assert len(serveur.posts) == 1, "échec réseau : le formulaire a été renvoyé automatiquement"
    assert alerte.count() == 1
    assert alerte.first.is_visible()

    # 2) Le formulaire redevient utilisable : un nouveau geste de l'utilisateur
    #    envoie exactement une requête de plus. Cette fois le serveur répond 500.
    serveur.reponse_post = 500
    page.get_by_test_id("envoyer").click(no_wait_after=True, timeout=2000)
    _attendre(page, lambda: len(serveur.posts) >= 2)
    assert len(serveur.posts) == 2, "le formulaire en échec n'accepte plus de nouvel envoi"

    # 3) Échec HTTP : pas de resoumission automatique non plus.
    _attendre(page, lambda: len(serveur.posts) >= 3, delai_s=1.5)

    assert len(serveur.posts) == 2, "échec HTTP : le formulaire a été renvoyé automatiquement"
    assert alerte.first.is_visible()
    assert page.get_by_test_id("envoyer").is_enabled()


def test_ac3_confirmation_annulee_ne_verrouille_pas(banc: Any) -> None:
    """AC3 — Une confirmation data-confirm annulée ne verrouille pas le formulaire : une
    confirmation acceptée ensuite, même suivie d'un double clic, envoie exactement une
    requête."""
    serveur, ouvrir = banc
    reponse = {"accepter": False}

    def dialogue(d: Any) -> None:
        if reponse["accepter"]:
            d.accept()
        else:
            d.dismiss()

    page = ouvrir(
        '<form method="post" action="/supprimer" data-confirm="Supprimer ?"'
        ' data-testid="formulaire">'
        '<button type="submit" data-testid="envoyer">Supprimer</button>'
        "</form>"
    )
    page.on("dialog", dialogue)

    page.get_by_test_id("envoyer").click(no_wait_after=True)
    page.wait_for_timeout(300)
    assert len(serveur.posts) == 0, "une confirmation annulée ne doit rien envoyer"

    reponse["accepter"] = True
    centre = _centre(page, "envoyer")
    page.get_by_test_id("envoyer").click(no_wait_after=True)
    _attendre(page, lambda: len(serveur.posts) >= 1)
    _cliquer_pendant_envoi(page, centre)
    _attendre(page, lambda: len(serveur.posts) >= 2, delai_s=1.0)

    assert len(serveur.posts) == 1


def test_ac4_bouton_nomme_une_requete_avec_sa_valeur(banc: Any) -> None:
    """AC4 — Un double clic sur un bouton de soumission nommé envoie exactement une
    requête, et elle porte la paire name/value de ce bouton."""
    serveur, ouvrir = banc
    page = ouvrir(
        '<form method="post" action="/statut" data-testid="formulaire">'
        '<input type="hidden" name="id" value="42">'
        '<button type="submit" name="status" value="valide" data-testid="valider">'
        "Valider</button>"
        '<button type="submit" name="status" value="refuse" data-testid="refuser">'
        "Refuser</button>"
        "</form>"
    )

    centre = _centre(page, "valider")
    page.get_by_test_id("valider").click(no_wait_after=True)
    _attendre(page, lambda: len(serveur.posts) >= 1)
    _cliquer_pendant_envoi(page, centre)
    _attendre(page, lambda: len(serveur.posts) >= 2, delai_s=1.0)

    assert len(serveur.posts) == 1
    corps = serveur.posts[0]["corps"]
    assert "status=valide" in corps.split("&")
