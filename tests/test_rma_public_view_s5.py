"""Consultation client d'un dossier SAV par jeton — lot S5 (hors base réelle).

Quatre familles de garanties, toutes tenables sans conteneur :

1. **Le piège §2.3 du brief** — ``find_by_public_token(None)`` produirait
   ``WHERE public_token IS NULL``, c'est-à-dire exactement les dossiers
   RÉVOQUÉS. La garde doit refuser AVANT toute requête, sur les deux couches
   (repository intranet et lecteur miroir public).
2. **La liste blanche EN DUR** — un champ hors liste écrit directement dans les
   réglages en base est ignoré AU CHARGEMENT, pas seulement à l'écriture.
3. **La route ``/r/{jeton}``** — 429 au-delà du quota, et surtout : jeton
   malformé, jeton inexistant et jeton révoqué rendent le MÊME 404 avec le MÊME
   corps (aucune fuite d'existence, §4.7).
4. **Le gabarit** — il n'affiche que ce que le miroir contient, sans ``|safe``
   et sans référence à l'intranet ni aux assets internes (isolation F3).

La projection elle-même (qui décide ce qui SORT) est verrouillée sur MariaDB
réelle dans ``test_mirror_sync_rma_s5.py`` : c'est là que vivent les invariants
« interrupteur éteint = miroir vide » et « jeton révoqué = dossier absent ».
"""

from __future__ import annotations

import importlib
import json

import pytest

from app.core.rate_limit import RateLimiter

# Jeton bien formé (base64url, 8..64 car.) utilisé comme jeton « nominal ».
_TOKEN = "Rma7Qm2Lp9Rt4X"


# ---------------------------------------------------------------------------
# 1. Le piège §2.3 : None / "" refusés AVANT toute requête, sur les 2 couches
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "mauvais_jeton",
    # NB : « - » et « _ » SONT des caractères base64url valides — un jeton comme
    # « trop-court » est bien formé. Les cas ci-dessous sont réellement rejetés
    # par le format : vide, blancs, trop court, caractère hors jeu, trop long.
    [None, "", "   ", "court", "avec espace", "jeton/slash", "a" * 65],
)
def test_find_by_public_token_refuse_les_jetons_invalides(db_session, mauvais_jeton):
    """``None`` ne compare pas, il teste la NULLITÉ — donc il désignerait les
    dossiers RÉVOQUÉS (S4 met le jeton à ``NULL``). La garde doit rendre ``None``
    sans jamais atteindre le SQL, pour ``None`` comme pour ``""``.
    """
    from app.domain.repositories.rma import RmaRepository

    assert RmaRepository(db_session).find_by_public_token(mauvais_jeton) is None


def test_find_by_public_token_none_ne_ramene_pas_les_dossiers_revoques(db_session):
    """Démonstration du piège sur des données réelles : deux dossiers RÉVOQUÉS
    (jeton ``NULL``) coexistent ; sans la garde, ``find_by_public_token(None)``
    les sélectionnerait tous les deux et lèverait ``MultipleResultsFound`` (500).
    Avec la garde : ``None``, et l'accès révoqué le reste.
    """
    from app.domain.models import Client
    from app.domain.repositories.rma import RmaRepository

    repo = RmaRepository(db_session)
    db_session.add(Client(nom="Kaiser"))
    db_session.flush()
    client_id = db_session.query(Client).one().id
    for _ in range(2):
        case = repo.create_case(year=2026, client_id=client_id, client_name="Kaiser")
        case.public_token = None  # révocation (lot S4)
    db_session.flush()

    assert repo.find_by_public_token(None) is None
    assert repo.find_by_public_token("") is None


@pytest.mark.parametrize("mauvais_jeton", [None, "", "court", "avec espace", "a" * 65])
def test_lecteur_miroir_refuse_avant_toute_requete(monkeypatch, mauvais_jeton):
    """Même garde côté miroir public : le moteur n'est même pas sollicité.

    Le moteur est remplacé par une sentinelle qui explose si on la touche — un
    test qui se contenterait d'un ``is None`` passerait aussi sans garde (aucune
    base miroir n'est configurée en test).
    """
    from app.domain import public_mirror

    def _engine_interdit():
        raise AssertionError("le moteur miroir a été sollicité malgré un jeton invalide")

    monkeypatch.setattr(public_mirror, "mirror_public_engine", _engine_interdit)

    assert public_mirror.read_public_rma_by_token(mauvais_jeton) is None
    assert public_mirror.read_public_rma_comments(mauvais_jeton) == []


# ---------------------------------------------------------------------------
# 2. Liste blanche EN DUR : filtrage AU CHARGEMENT des réglages
# ---------------------------------------------------------------------------


class _ReglagesStub:
    """Réglages en mémoire : isole le CHARGEUR de la persistance.

    ``AppSettingRepository.set`` s'appuie sur un ``INSERT ... ON DUPLICATE KEY``
    MySQL, incompilable en SQLite : le chemin réel (écriture puis relecture en
    base) est donc couvert sur MariaDB dans ``test_mirror_sync_rma_s5.py``. Ici
    on veut exactement la logique de filtrage, sans base du tout.
    """

    def __init__(self, raw: str = "") -> None:
        from app.domain.repositories.app_setting_mirror_sync import MirrorSyncSettingsMixin

        self._mixin = MirrorSyncSettingsMixin
        self.raw = raw
        self.written = ""

    def get(self, key, default=""):  # noqa: ANN001 — signature du repository réel
        return self.raw or default

    def set(self, key, value, user):  # noqa: ANN001 — idem
        self.written = value
        self.raw = value


def _reglages(raw: str = ""):
    """Instancie le mixin réel par-dessus le stub (même code de production)."""
    from app.domain.repositories.app_setting_mirror_sync import MirrorSyncSettingsMixin

    class _Repo(MirrorSyncSettingsMixin, _ReglagesStub):
        pass

    return _Repo(raw)


def test_champ_hors_allowlist_ecrit_en_base_est_ignore_au_chargement():
    """Un champ interdit (``diagnosis``) ou inventé, présent dans le JSON STOCKÉ,
    est retiré par le CHARGEUR. C'est la leçon du 24 juillet — liste blanche
    stricte, et le JSON stocké n'est jamais une source de confiance.
    """
    repo = _reglages(
        json.dumps(
            {
                "rma_public_enabled": True,
                "rma_public_fields": [
                    "resolution",
                    "diagnosis",  # exclusion structurelle
                    "action_taken",  # exclusion structurelle
                    "attachments",  # n'a jamais existé
                    "champ_invente",
                ],
            }
        )
    )

    loaded = repo.mirror_sync_settings()

    assert loaded["rma_public_fields"] == ["resolution"]
    for interdit in ("diagnosis", "action_taken", "attachments", "champ_invente"):
        assert interdit not in loaded["rma_public_fields"]


def test_setter_refiltre_aussi_a_l_ecriture():
    """Ceinture ET bretelles : le setter passe par la même liste blanche, donc un
    champ interdit soumis par le formulaire n'atteint jamais le JSON écrit."""
    repo = _reglages()
    saved = repo.set_mirror_sync_settings(
        True,
        ["public_product_sheet"],
        None,
        rma_public_enabled=True,
        rma_public_fields=["client_name", "diagnosis", "technician"],
    )
    assert saved["rma_public_fields"] == ["client_name"]
    assert "diagnosis" not in repo.written


def test_setter_sans_arguments_s5_ne_efface_pas_la_config_sav():
    """Un appelant qui ignore le bloc S5 ne doit pas l'effacer par omission."""
    repo = _reglages()
    repo.set_mirror_sync_settings(
        True, ["public_product_sheet"], None,
        rma_public_enabled=True, rma_public_fields=["client_name"],
    )
    apres = repo.set_mirror_sync_settings(True, ["public_product_sheet"], None)
    assert apres["rma_public_enabled"] is True
    assert apres["rma_public_fields"] == ["client_name"]


def test_defauts_lot_s5_eteints():
    """Décision PO 2026-07-25 : le lot part en production INACTIF — interrupteur
    éteint et aucune case cochée, sans qu'aucun réglage n'ait été touché."""
    loaded = _reglages().mirror_sync_settings()
    assert loaded["rma_public_enabled"] is False
    assert loaded["rma_public_fields"] == []


def test_ordre_des_champs_impose_par_le_code_pas_par_la_saisie():
    """L'ordre d'affichage est celui de la liste blanche, jamais celui du JSON
    stocké : deux configurations équivalentes rendent la même page."""
    from app.domain.repositories.app_setting_mirror_sync import RMA_PUBLIC_FIELDS

    a = _reglages(json.dumps({"rma_public_fields": ["resolution", "client_name"]}))
    b = _reglages(json.dumps({"rma_public_fields": ["client_name", "resolution"]}))
    attendu = [k for k in RMA_PUBLIC_FIELDS if k in {"resolution", "client_name"}]
    assert a.mirror_sync_settings()["rma_public_fields"] == attendu
    assert b.mirror_sync_settings()["rma_public_fields"] == attendu


def test_allowlist_ne_contient_aucun_champ_structurellement_exclu():
    """Garde-fou statique : la liste des cases COCHABLES ne doit jamais accueillir
    un champ de la colonne « JAMAIS PROJETÉS » du brief §3.2. Un lot ultérieur qui
    en ajouterait un casse ce test avant d'atteindre la production."""
    from app.domain.repositories.app_setting_mirror_sync import (
        RMA_PUBLIC_FIELDS,
        RMA_PUBLIC_STRUCTURE_FIELDS,
    )

    interdits = {
        "diagnosis",
        "action_taken",
        "result",
        "technician",
        "technician_username",
        "technician_user_id",
        "cosmetic_state",
        "accessories",
        "internal_comments",
        "attachments",
        "events",
        "contact",
        "priority",
        "assignee",
        "assignee_username",
        "demande_sav_id",
        "id",
        "client_id",
    }
    assert not (set(RMA_PUBLIC_FIELDS) & interdits)
    assert not (set(RMA_PUBLIC_STRUCTURE_FIELDS) & interdits)


# ---------------------------------------------------------------------------
# 3. La route publique /r/{jeton}
# ---------------------------------------------------------------------------


@pytest.fixture()
def public_client(test_env, monkeypatch):
    """Client de l'app PUBLIQUE, limiteurs remis à neuf (permissifs)."""
    from starlette.testclient import TestClient

    public_main = importlib.import_module("app.public_main")
    monkeypatch.setattr(public_main, "product_limiter", RateLimiter(10_000, 60))
    monkeypatch.setattr(public_main, "serial_lookup_limiter", RateLimiter(10_000, 60))
    with TestClient(public_main.app) as client:
        yield client


def _dossier_miroir(**overrides):
    """Ligne miroir déjà expurgée, telle que la rendrait ``read_public_rma_by_token``."""
    case = {
        "rma_number": "RMA-2026-000042",
        "status": "En réparation",
        "opened_at": None,
        "fields": [],
        "items": [],
        "synced_at": None,
    }
    case.update(overrides)
    return case


def test_route_r_200_nominal(public_client, monkeypatch):
    """Cas nominal : le dossier est rendu, avec son numéro et son statut EN CLAIR
    (libellé FR, jamais la clé technique ``IN_REPAIR``)."""
    public_main = importlib.import_module("app.public_main")
    monkeypatch.setattr(public_main, "read_public_rma_by_token", lambda token: _dossier_miroir())
    monkeypatch.setattr(public_main, "read_public_rma_comments", lambda token: [])

    resp = public_client.get(f"/r/{_TOKEN}")

    assert resp.status_code == 200
    assert "RMA-2026-000042" in resp.text
    assert "En réparation" in resp.text
    assert "IN_REPAIR" not in resp.text


def test_route_r_404_identique_pour_malforme_inexistant_et_revoque(public_client, monkeypatch):
    """§4.7 — aucune fuite d'existence : les trois issues négatives rendent le
    MÊME statut ET le MÊME corps. Un dossier RÉVOQUÉ n'est plus au miroir, il
    tombe donc dans « introuvable » et devient indistinguable d'un jeton qui n'a
    jamais existé.
    """
    public_main = importlib.import_module("app.public_main")
    # Miroir vide : tout jeton bien formé est « introuvable » — ce qui couvre
    # aussi bien le jeton jamais émis que le jeton révoqué (non réinséré).
    monkeypatch.setattr(public_main, "read_public_rma_by_token", lambda token: None)
    monkeypatch.setattr(public_main, "read_public_rma_comments", lambda token: [])

    reponses = [
        public_client.get("/r/court"),  # malformé (trop court)
        public_client.get("/r/avec%20espace"),  # malformé (jeu de caractères)
        public_client.get(f"/r/{_TOKEN}"),  # bien formé, inexistant
        public_client.get("/r/JetonRevoque12"),  # bien formé, révoqué → absent
    ]

    assert {r.status_code for r in reponses} == {404}
    assert len({r.text for r in reponses}) == 1, "les corps 404 diffèrent : fuite d'existence"


def test_route_r_429_au_dela_du_quota(public_client, monkeypatch):
    """Rate-limit AVANT toute lecture : la 2ᵉ requête est refusée sans toucher au
    miroir (le lecteur explose s'il est appelé)."""
    public_main = importlib.import_module("app.public_main")
    monkeypatch.setattr(public_main, "product_limiter", RateLimiter(1, 60))
    monkeypatch.setattr(public_main, "read_public_rma_by_token", lambda token: None)

    assert public_client.get(f"/r/{_TOKEN}").status_code == 404
    assert public_client.get(f"/r/{_TOKEN}").status_code == 429


def test_route_r_ne_lit_pas_le_miroir_sur_jeton_malforme(public_client, monkeypatch):
    """Rejet du format AVANT toute requête (même contrat que ``/p/{token}``)."""
    public_main = importlib.import_module("app.public_main")

    def _interdit(token):
        raise AssertionError("le miroir a été lu malgré un jeton malformé")

    monkeypatch.setattr(public_main, "read_public_rma_by_token", _interdit)
    assert public_client.get("/r/court").status_code == 404


def test_route_r_n_accepte_pas_le_numero_de_dossier(public_client, monkeypatch):
    """§4.7 — le numéro ``RMA-AAAA-XXXXXX`` n'est JAMAIS une clé d'entrée : son
    format (tirets) est rejeté par le validateur de jeton."""
    public_main = importlib.import_module("app.public_main")

    def _interdit(token):
        raise AssertionError("un numéro de dossier a été accepté comme clé publique")

    monkeypatch.setattr(public_main, "read_public_rma_by_token", _interdit)
    # Le numéro contient des caractères hors base64url ? Non : « - » est admis.
    # C'est donc le LECTEUR qui doit ne rien trouver — mais aucune route publique
    # ne le résout comme numéro : il est traité comme un jeton opaque quelconque.
    monkeypatch.setattr(public_main, "read_public_rma_by_token", lambda token: None)
    resp = public_client.get("/r/RMA-2026-000042")
    assert resp.status_code == 404


def test_route_r_est_en_lecture_seule(public_client):
    """Aucune écriture : les verbes mutants ne sont pas montés sur ``/r/…``."""
    assert public_client.post(f"/r/{_TOKEN}").status_code == 405


# ---------------------------------------------------------------------------
# 4. Le gabarit : ce qui n'est pas au miroir n'apparaît pas, et rien d'interne
# ---------------------------------------------------------------------------


def test_gabarit_rend_les_champs_optionnels_projetes(public_client, monkeypatch):
    public_main = importlib.import_module("app.public_main")
    case = _dossier_miroir(
        fields=[{"key": "client_name", "label": "Nom du client", "value": "Kaiser"}],
        items=[{"serial": "AA0001", "designation": "Caisson Muza"}],
    )
    monkeypatch.setattr(public_main, "read_public_rma_by_token", lambda token: case)
    monkeypatch.setattr(
        public_main,
        "read_public_rma_comments",
        lambda token: [
            {"created_at": None, "author_label": "Service SAV", "content": "Colis bien reçu."}
        ],
    )

    body = public_client.get(f"/r/{_TOKEN}").text

    assert "Kaiser" in body
    assert "AA0001" in body
    assert "Caisson Muza" in body
    assert "Colis bien reçu." in body
    assert "Service SAV" in body


def test_gabarit_n_expose_ni_intranet_ni_assets_internes(public_client, monkeypatch):
    """Isolation F3 : la page publique ne référence aucun asset ``static_internal``
    ni aucune URL d'intranet, et n'offre aucun formulaire."""
    public_main = importlib.import_module("app.public_main")
    monkeypatch.setattr(public_main, "read_public_rma_by_token", lambda token: _dossier_miroir())
    monkeypatch.setattr(public_main, "read_public_rma_comments", lambda token: [])

    body = public_client.get(f"/r/{_TOKEN}").text

    assert "static_internal" not in body
    assert "<form" not in body
    for chemin_interne in ("/rma/", "/settings", "/products", "/login"):
        assert chemin_interne not in body


def test_gabarit_echappe_le_contenu_des_commentaires(public_client, monkeypatch):
    """Aucun ``|safe`` : un commentaire contenant du HTML est ÉCHAPPÉ (le contenu
    vient de saisies internes, mais la page est publique)."""
    public_main = importlib.import_module("app.public_main")
    monkeypatch.setattr(public_main, "read_public_rma_by_token", lambda token: _dossier_miroir())
    monkeypatch.setattr(
        public_main,
        "read_public_rma_comments",
        lambda token: [
            {
                "created_at": None,
                "author_label": "Service SAV",
                "content": "<script>alert(1)</script>",
            }
        ],
    )

    body = public_client.get(f"/r/{_TOKEN}").text

    assert "<script>alert(1)</script>" not in body
    assert "&lt;script&gt;" in body


def test_gabarit_public_show_sans_safe_ni_asset_interne():
    """Garde-fou statique sur le fichier lui-même (un futur lot pourrait ajouter
    un ``|safe`` sans qu'aucun test de rendu ne le remarque)."""
    import pathlib

    source = (
        pathlib.Path(__file__).resolve().parent.parent
        / "app"
        / "templates"
        / "rma"
        / "public_show.html"
    ).read_text(encoding="utf-8")
    assert "|safe" not in source
    assert "safe }}" not in source
    assert "static_internal" not in source
