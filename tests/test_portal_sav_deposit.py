"""Dépôt d'une demande SAV depuis l'espace client (lot S8) — tests HTTP bout-en-bout.

``TestClient`` sur la VRAIE app publique (``app.public_main``), services portail
injectés en mémoire (helpers partagés ``portal_app``/``do_login`` de
``test_portal_web_auth``). Le canal est le PORTAIL AUTHENTIFIÉ : l'ancien
formulaire public anonyme ``/sav`` n'est jamais sollicité ici et reste éteint.

Couverture (brief S8 §5) :
- authentification obligatoire, canal débranchable (interrupteur PO) ;
- ÉTANCHÉITÉ : un compte ne dépose que sur un produit de SON entreprise, y
  compris en FORÇANT l'identifiant du produit d'une autre entreprise ;
- photos : au-delà de 4 refusé, au-delà de 8 Mo refusé, non-image DÉGUISÉE en
  image refusée SUR LE CONTENU, nom de fichier hostile assaini ;
- quota par compte et rate-limit : refus propre, sans donnée client dans le
  message ;
- P-2 : la réponse ne contient NI statut, NI numéro RMA, NI information interne
  (vérification du CORPS rendu, pas seulement du code HTTP) ;
- D9 : aucun ``RmaCase`` n'existe où que ce soit à l'issue du parcours (voir
  aussi ``tests/test_portal_sav_intake.py``, qui le prouve après la relève).
"""

from __future__ import annotations

import io

from test_portal_web_auth import do_login, portal_app, session_form_csrf

PRODUCT_SERIAL = "MUZA-000189"
OTHER_SERIAL = "MUZA-000999"
VALID_PROBLEM = "Le driver ne s'allume plus depuis la derniere mise en service."

# Images MINIMALES mais de signature VALIDE (magic bytes réels) : le service
# renifle le contenu, pas l'extension.
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
GIF = b"GIF89a" + b"\x00" * 64
WEBP = b"RIFF\x00\x00\x00\x00WEBP" + b"\x00" * 64
# Fichier NON-IMAGE (exécutable ELF) que l'on va DÉGUISER en JPEG : extension
# mensongère ET Content-Type mensonger. Le refus doit venir du CONTENU.
NOT_AN_IMAGE = b"\x7fELF\x02\x01\x01\x00" + b"\x00" * 64


def grant_product(env, serial: str = PRODUCT_SERIAL, organization=None):
    """Pose un droit produit ACTIF pour l'entreprise (ou celle indiquée)."""
    return env.services.assets.grant(
        (organization or env.organization).id, "product", serial
    )


def deposit(
    client,
    *,
    portal_asset_id: str,
    csrf: str | None = None,
    name: str = "Jean Client",
    email: str = "jean@example.test",
    phone: str = "",
    problem: str = VALID_PROBLEM,
    photos: list[tuple[str, bytes, str]] | None = None,
):
    """POST /client/sav (multipart), CSRF de session par défaut.

    Le jeton est lu sur ``/client`` (et non sur le formulaire SAV) : il est
    DÉRIVÉ de la session, donc identique partout — et cela permet de tester des
    situations où le formulaire n'est même pas rendu (aucun produit accessible).
    """
    data = {
        "csrf_token": csrf if csrf is not None else session_form_csrf(client),
        "portal_asset_id": portal_asset_id,
        "contact_name": name,
        "contact_email": email,
        "contact_phone": phone,
        "probleme": problem,
    }
    files = [
        ("photos", (filename, io.BytesIO(content), content_type))
        for filename, content, content_type in (photos or [])
    ]
    return client.post("/client/sav", data=data, files=files or None)


# ---------------------------------------------------------------------------
# Disponibilité du canal / authentification
# ---------------------------------------------------------------------------


def test_formulaire_exige_une_session():
    """Décision D9 : le canal est AUTHENTIFIÉ — pas de dépôt anonyme."""
    with portal_app() as (_env, client):
        for response in (client.get("/client/sav"), client.post("/client/sav", data={})):
            assert response.status_code == 303
            assert response.headers["location"] == "/client/login"


def test_canal_eteint_par_interrupteur_repond_404(monkeypatch):
    """Brief §8 : le PO peut garder le canal fermé — 404 neutre, comme non déployé."""
    from app.core.config import get_settings

    with portal_app() as (env, client):
        do_login(client)
        grant_product(env)
        assert client.get("/client/sav").status_code == 200

        monkeypatch.setenv("APSYS_PORTAL_SAV_ENABLED", "false")
        get_settings.cache_clear()
        try:
            assert client.get("/client/sav").status_code == 404
            assert client.post("/client/sav", data={}).status_code == 404
        finally:
            get_settings.cache_clear()


def test_formulaire_ne_liste_que_les_produits_de_l_entreprise():
    """Le sélecteur ne montre que les produits rattachés au compte connecté."""
    with portal_app() as (env, client):
        other = env.organizations.create(
            public_key="22222222-2222-4222-8222-222222222222",
            display_name="AUTRE",
            created_by_user_id=None,
        )
        mine = grant_product(env)
        grant_product(env, OTHER_SERIAL, organization=other)
        do_login(client)
        page = client.get("/client/sav")
        assert page.status_code == 200
        assert mine.portal_asset_id in page.text
        assert PRODUCT_SERIAL in page.text
        # Ni la série ni l'identifiant opaque de l'autre entreprise n'apparaissent.
        assert OTHER_SERIAL not in page.text


def test_sans_aucun_produit_le_formulaire_est_remplace_par_un_message():
    with portal_app() as (_env, client):
        do_login(client)
        page = client.get("/client/sav")
        assert page.status_code == 200
        assert "Aucun produit" in page.text
        assert 'action="/client/sav"' not in page.text


def test_csrf_obligatoire_sur_le_depot():
    with portal_app() as (env, client):
        access = grant_product(env)
        do_login(client)
        response = deposit(client, portal_asset_id=access.portal_asset_id, csrf="faux")
        assert response.status_code == 403
        assert not env.sav_repo.rows


# ---------------------------------------------------------------------------
# ÉTANCHÉITÉ — le test qui compte
# ---------------------------------------------------------------------------


def test_etancheite_identifiant_force_d_une_autre_entreprise_refuse():
    """⚠️ LE test du lot : le rattachement est vérifié CÔTÉ SERVEUR, DEPUIS LA
    SESSION — jamais depuis l'identifiant fourni par le formulaire.

    Le client forge l'identifiant opaque du produit d'une AUTRE entreprise : la
    demande est refusée, rien n'est déposé, et le message est le MÊME que pour un
    identifiant inconnu (aucune fuite d'existence).
    """
    with portal_app() as (env, client):
        other = env.organizations.create(
            public_key="33333333-3333-4333-8333-333333333333",
            display_name="AUTRE",
            created_by_user_id=None,
        )
        foreign = grant_product(env, OTHER_SERIAL, organization=other)
        grant_product(env)  # le compte a bien SON produit, ce n'est pas ça qui bloque
        do_login(client)

        forced = deposit(client, portal_asset_id=foreign.portal_asset_id)
        assert forced.status_code == 200
        assert "Produit introuvable ou non accessible." in forced.text
        assert not env.sav_repo.rows, "aucune demande ne doit être déposée"

        unknown = deposit(
            client, portal_asset_id="00000000-0000-4000-8000-000000000000"
        )
        # Corps IDENTIQUE : « d'une autre entreprise » et « inconnu » ne se
        # distinguent pas (même patron que la recherche portail).
        assert "Produit introuvable ou non accessible." in unknown.text
        assert not env.sav_repo.rows


def test_etancheite_droit_revoque_refuse():
    """Un droit RÉVOQUÉ ne permet plus de déposer (refus par défaut)."""
    with portal_app() as (env, client):
        access = grant_product(env)
        env.services.assets.revoke(access.id, env.organization.id)
        do_login(client)
        response = deposit(client, portal_asset_id=access.portal_asset_id)
        assert "Produit introuvable ou non accessible." in response.text
        assert not env.sav_repo.rows


def test_serie_brute_n_est_jamais_une_cle_acceptee():
    """La série ne peut pas servir d'identifiant : seul l'id opaque est résolu."""
    with portal_app() as (env, client):
        grant_product(env)
        do_login(client)
        response = deposit(client, portal_asset_id=PRODUCT_SERIAL)
        assert "Produit introuvable ou non accessible." in response.text
        assert not env.sav_repo.rows


# ---------------------------------------------------------------------------
# Dépôt réussi + P-2 (« Demande reçue » et RIEN de plus)
# ---------------------------------------------------------------------------


def test_depot_reussi_puis_demande_recue_et_rien_de_plus():
    """P-2 : le CORPS rendu ne porte ni statut, ni numéro, ni info interne."""
    with portal_app() as (env, client):
        access = grant_product(env)
        do_login(client)
        response = deposit(
            client,
            portal_asset_id=access.portal_asset_id,
            phone="+33 6 01 02 03 04",
            photos=[("panne.png", PNG, "image/png")],
        )
        assert response.status_code == 303
        assert response.headers["location"] == "/client/sav?recu=1"

        page = client.get("/client/sav?recu=1")
        assert page.status_code == 200
        assert "Demande re" in page.text  # « Demande reçue. » (entités HTML)

        lowered = page.text.lower()
        # Aucun numéro de dossier, aucun vocabulaire de statut interne, aucun
        # identifiant de demande, aucun état de relève.
        for forbidden in (
            "rma-",
            "nouvelle",
            "en_cours",
            "en cours",
            "terminee",
            "pending",
            "collected",
            "demandes_sav",
            "dossier n",
        ):
            assert forbidden not in lowered, f"fuite d'information interne : {forbidden!r}"
        assert str(env.sav_repo.rows[1]["public_key"]) not in page.text

        # La demande est bien déposée, en attente de relève, avec sa photo.
        row = env.sav_repo.rows[1]
        assert row["collect_state"] == "pending"
        assert row["organization_id"] == env.organization.id
        assert row["account_id"] == env.account.id
        assert row["normalized_serial"] == PRODUCT_SERIAL
        assert row["contact_phone"] == "+33 6 01 02 03 04"
        assert row["photo_count"] == 1
        assert env.sav_repo.photos[1]["content"] == PNG
        assert env.sav_repo.photos[1]["content_type"] == "image/png"


def test_depot_sans_photo_accepte():
    """Les photos sont FACULTATIVES (P-1 autorise plusieurs, n'en exige aucune)."""
    with portal_app() as (env, client):
        access = grant_product(env)
        do_login(client)
        assert deposit(client, portal_asset_id=access.portal_asset_id).status_code == 303
        assert env.sav_repo.rows[1]["photo_count"] == 0


def test_quatre_photos_de_formats_differents_acceptees():
    with portal_app() as (env, client):
        access = grant_product(env)
        do_login(client)
        response = deposit(
            client,
            portal_asset_id=access.portal_asset_id,
            photos=[
                ("a.png", PNG, "image/png"),
                ("b.jpg", JPEG, "image/jpeg"),
                ("c.gif", GIF, "image/gif"),
                ("d.webp", WEBP, "image/webp"),
            ],
        )
        assert response.status_code == 303
        assert env.sav_repo.rows[1]["photo_count"] == 4
        assert {row["content_type"] for row in env.sav_repo.photos.values()} == {
            "image/png",
            "image/jpeg",
            "image/gif",
            "image/webp",
        }


# ---------------------------------------------------------------------------
# Photos : les garde-fous, un par un
# ---------------------------------------------------------------------------


def test_cinquieme_photo_refusee():
    with portal_app() as (env, client):
        access = grant_product(env)
        do_login(client)
        response = deposit(
            client,
            portal_asset_id=access.portal_asset_id,
            photos=[(f"p{i}.png", PNG, "image/png") for i in range(5)],
        )
        assert response.status_code == 200
        assert "4 photos au maximum" in response.text
        assert not env.sav_repo.rows


def test_photo_trop_volumineuse_refusee():
    """Au-delà du plafond par photo : refus (plafond abaissé pour le test)."""
    with portal_app(sav_photo_max_bytes=1024) as (env, client):
        access = grant_product(env)
        do_login(client)
        response = deposit(
            client,
            portal_asset_id=access.portal_asset_id,
            photos=[("grosse.png", PNG + b"\x00" * 4096, "image/png")],
        )
        assert response.status_code == 200
        assert "trop volumineuse" in response.text
        assert not env.sav_repo.rows


def test_non_image_deguisee_en_image_refusee_sur_le_contenu():
    """⚠️ Le format est vérifié SUR LE CONTENU RÉEL.

    Extension mensongère (« .jpg ») ET ``Content-Type`` mensonger
    (« image/jpeg ») : seul le contenu (un binaire ELF) décide. Refus.
    """
    with portal_app() as (env, client):
        access = grant_product(env)
        do_login(client)
        response = deposit(
            client,
            portal_asset_id=access.portal_asset_id,
            photos=[("innocent.jpg", NOT_AN_IMAGE, "image/jpeg")],
        )
        assert response.status_code == 200
        assert "Seules des images sont accept" in response.text
        assert not env.sav_repo.rows


def test_image_valide_avec_extension_mensongere_acceptee_sur_le_contenu():
    """Contre-épreuve : une VRAIE image nommée « .txt » et déclarée « text/plain »
    est ACCEPTÉE — la preuve que la décision vient bien du contenu, pas du nom."""
    with portal_app() as (env, client):
        access = grant_product(env)
        do_login(client)
        response = deposit(
            client,
            portal_asset_id=access.portal_asset_id,
            photos=[("photo.txt", PNG, "text/plain")],
        )
        assert response.status_code == 303
        assert env.sav_repo.photos[1]["content_type"] == "image/png"


def test_nom_de_fichier_hostile_assaini():
    """Chemin, remontée de répertoire, guillemet, CR/LF : tout est neutralisé.

    Le binaire vit en base (aucune traversée possible par construction) ; ce
    nettoyage protège l'affichage et l'en-tête ``Content-Disposition``.
    """
    with portal_app() as (env, client):
        access = grant_product(env)
        do_login(client)
        hostile = '../../etc/pa"ss wd\r\n.png'
        assert deposit(
            client,
            portal_asset_id=access.portal_asset_id,
            photos=[(hostile, PNG, "image/png")],
        ).status_code == 303
        stored = env.sav_repo.photos[1]["original_filename"]
        assert stored is not None
        for forbidden in ("/", "\\", "..", '"', "\r", "\n", " "):
            assert forbidden not in stored, f"caractère {forbidden!r} non assaini"


# ---------------------------------------------------------------------------
# Saisie
# ---------------------------------------------------------------------------


def test_un_champ_texte_envoye_comme_fichier_est_ignore():
    """Durcissement : un champ TEXTE envoyé en tant que FICHIER ne passe pas.

    Sans garde, ``str(form.get("contact_name"))`` donnerait la représentation
    Python de l'``UploadFile`` — assez courte pour franchir les contrôles de
    longueur et finir stockée en base comme nom de contact.
    """
    with portal_app() as (env, client):
        access = grant_product(env)
        do_login(client)
        response = client.post(
            "/client/sav",
            data={
                "csrf_token": session_form_csrf(client),
                "portal_asset_id": access.portal_asset_id,
                "contact_email": "jean@example.test",
                "probleme": VALID_PROBLEM,
            },
            # ``contact_name`` arrive comme un FICHIER, pas comme un champ texte.
            files=[("contact_name", ("nom.txt", io.BytesIO(b"Jean Client"), "text/plain"))],
        )
        assert response.status_code == 200
        assert "Nom de contact obligatoire" in response.text
        assert not env.sav_repo.rows


def test_champs_de_contact_valides():
    with portal_app() as (env, client):
        access = grant_product(env)
        do_login(client)
        cases = (
            ({"name": ""}, "Nom de contact obligatoire"),
            ({"email": "pas-une-adresse"}, "Adresse e-mail invalide"),
            ({"phone": "06/01/02{}"}, "phone invalide"),  # « Numéro de téléphone invalide. »
            ({"problem": "court"}, "10 caract"),
            ({"problem": "x" * 2001}, "trop longue"),
        )
        for overrides, expected in cases:
            response = deposit(client, portal_asset_id=access.portal_asset_id, **overrides)
            assert response.status_code == 200, overrides
            assert expected.lower() in response.text.lower(), overrides
        assert not env.sav_repo.rows


# ---------------------------------------------------------------------------
# Quota et rate-limit
# ---------------------------------------------------------------------------


def test_quota_par_compte_atteint_refuse_proprement():
    """Quota quotidien : refus GÉNÉRIQUE, sans aucune donnée saisie par le client."""
    with portal_app(sav_daily_quota=2, sav_session_attempts=50, sav_ip_attempts=50) as (
        env,
        client,
    ):
        access = grant_product(env)
        do_login(client)
        for _ in range(2):
            assert deposit(client, portal_asset_id=access.portal_asset_id).status_code == 303

        blocked = deposit(
            client,
            portal_asset_id=access.portal_asset_id,
            name="Marie Secrete",
            email="marie.secrete@example.test",
            problem="Un probleme tres particulier et reconnaissable.",
        )
        assert blocked.status_code == 200
        assert "Trop de demandes" in blocked.text
        # Aucune donnée client dans le message de refus.
        for leak in ("Marie Secrete", "marie.secrete@example.test", "reconnaissable"):
            assert leak not in blocked.text
        assert len(env.sav_repo.rows) == 2


def test_quota_repart_apres_24h():
    """Fenêtre GLISSANTE : la 24e heure passée, le compte peut redéposer.

    Les fenêtres de session sont volontairement immenses ici : l'horloge du test
    est PARTAGÉE par la session et le quota, avancer de 24 h expirerait sinon la
    session avant qu'on ait pu tester le quota.
    """
    with portal_app(
        sav_daily_quota=1,
        sav_session_attempts=50,
        sav_ip_attempts=50,
        inactivity_seconds=10**7,
        absolute_seconds=10**7,
    ) as (
        env,
        client,
    ):
        access = grant_product(env)
        do_login(client)
        assert deposit(client, portal_asset_id=access.portal_asset_id).status_code == 303
        assert "Trop de demandes" in deposit(
            client, portal_asset_id=access.portal_asset_id
        ).text
        env.clock.advance(days=1, minutes=1)
        assert deposit(client, portal_asset_id=access.portal_asset_id).status_code == 303
        assert len(env.sav_repo.rows) == 2


def test_rate_limit_par_session_refuse_avant_toute_lecture_du_corps():
    with portal_app(sav_session_attempts=2, sav_daily_quota=99) as (env, client):
        access = grant_product(env)
        do_login(client)
        for _ in range(2):
            assert deposit(client, portal_asset_id=access.portal_asset_id).status_code == 303
        blocked = deposit(client, portal_asset_id=access.portal_asset_id)
        assert blocked.status_code == 429
        assert "Trop de tentatives" in blocked.text
        assert len(env.sav_repo.rows) == 2


# ---------------------------------------------------------------------------
# D9 — la promesse centrale, côté dépôt
# ---------------------------------------------------------------------------


def test_le_depot_ne_touche_jamais_au_module_rma():
    """⛔ D9 : le chemin de dépôt ne référence RIEN du module RMA.

    Preuve STATIQUE, complémentaire du test d'absence de ``RmaCase``
    (``tests/test_portal_sav_intake.py``) : l'application publique ne peut pas
    créer de dossier, puisqu'elle ne connaît même pas le code qui sait le faire —
    ni la base principale où il vivrait.

    Analyse par AST (imports + identifiants réellement utilisés), pas par
    ``in source`` : les commentaires et docstrings DOIVENT pouvoir parler de D9
    et nommer ``RmaCase`` pour expliquer ce qui est interdit.
    """
    import ast
    import pathlib

    forbidden_modules = ("app.application.rma", "app.domain.repositories.rma")
    forbidden_names = {"RmaCase", "RmaRepository", "rma_number", "reserve_next_rma_number"}
    root = pathlib.Path(__file__).resolve().parents[1] / "app"

    for relative in ("application/portal/sav_requests.py", "portal_web/routes.py"):
        tree = ast.parse((root / relative).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                modules = [node.module or ""]
            else:
                modules = []
            for module in modules:
                for forbidden in forbidden_modules:
                    assert not (module == forbidden or module.startswith(forbidden + ".")), (
                        f"{relative} importe {module!r} : le dépôt client ne doit "
                        "JAMAIS pouvoir créer un dossier ni un numéro RMA (D9)."
                    )
            if isinstance(node, ast.Name):
                assert node.id not in forbidden_names, f"{relative} utilise {node.id!r} (D9)"
            if isinstance(node, ast.Attribute):
                assert node.attr not in forbidden_names, f"{relative} utilise {node.attr!r} (D9)"
