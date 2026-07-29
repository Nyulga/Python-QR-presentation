"""Codes lisibles par machine sur la packing list (LOT C).

Les ERP de nos clients entrent leur stock en scannant un code qui contient LE
SEUL numéro de série. Ce fichier verrouille les décisions du lot :

- un code PAR LIGNE PRODUIT, contenant exactement le numéro de série ;
- trois formats (``code128`` par défaut / ``qr`` / ``none``), ``none`` rendant le
  même document sans aucun bloc code ;
- une valeur de réglage inconnue retombe sur le défaut SANS lever ;
- le réglage est LU AU RENDU, jamais gelé dans l'instantané ;
- le tableau ne porte que les informations de base : les champs logistiques ne
  sont plus imprimés, et le sous-ensemble devient le titre de séparation ;
- l'en-tête porte le CLIENT et non l'auteur du document ;
- aucun débordement de page, quel que soit le nombre de champs logistiques ;
- la route d'enregistrement du réglage exige ``reglages.modifier``.

⚠️ CE QUE CES TESTS NE PROUVENT PAS : ils vérifient la VALEUR et la POSITION
transmises à la primitive de dessin (``draw_qr``, ``Code128``), pas les pixels
produits. Aucune lecture optique n'est effectuée — décoder une image en test
demanderait une dépendance que ce lot n'ajoute pas. Qu'un scanner lise réellement
l'encre sur le papier reste à vérifier sur imprimante.
"""

from __future__ import annotations

import importlib
import re

import pytest
from reportlab.lib.units import mm
from starlette.testclient import TestClient

from app.core.config import get_settings

# Enregistre la fixture ``mariadb_engine`` (auto-skip si Docker absent) : le
# réglage s'écrit par un upsert MySQL, que SQLite ne sait pas compiler.
pytest_plugins = ["conftest_mariadb"]

# --- Géométrie de référence (le document est un A4 à marges de 15 mm) -------
PAGE_W_MM = 210.0
PAGE_H_MM = 297.0
MARGIN_MM = 15.0

SERIALS = ("IN-000001", "IN-000002", "A900001")


def _rows(serials=SERIALS, *, field_ids=(), bundle_of=(), client="ETS MARTIN", sous_ensemble=None):
    """Lignes d'instantané : une entrée par produit expédié."""

    return [
        {
            "serial": serial,
            "product_family": "Tete T4",
            "sous_ensemble": "Tete LED" if sous_ensemble is None else sous_ensemble,
            "reference_code": "TP458N",
            "reference_designation": "Projecteur LED CCT 40 W",
            "bundle_serial": "BDL000004" if serial in bundle_of else "",
            "client": client,
            "values": {str(fid): "valeur" for fid in field_ids},
        }
        for serial in serials
    ]


def _fields(count: int):
    return [{"id": i, "label": f"Champ logistique {i}"} for i in range(1, count + 1)]


@pytest.fixture()
def invariant_pdf(monkeypatch):
    """Rend la sortie reportlab DÉTERMINISTE (pas d'horodatage ni d'ID aléatoire).

    Sans cela, deux PDF identiques dans leur contenu diffèrent par leur date de
    création : la comparaison octet à octet du cas « none » serait impossible.
    """

    from reportlab import rl_config

    monkeypatch.setattr(rl_config, "invariant", 1)
    yield


@pytest.fixture()
def spies(monkeypatch):
    """Espionne les DEUX primitives de dessin sans les remplacer.

    Le dessin réel a toujours lieu (donc l'absence d'exception est prouvée) ; on
    enregistre en plus la valeur encodée et la boîte occupée, en millimètres.
    """

    from app.domain.labels import documents

    qr_calls: list[dict] = []
    bar_calls: list[dict] = []
    real_draw_qr = documents.draw_qr
    real_code128 = documents.Code128

    def spy_draw_qr(pdf, data, x, y, size, **kwargs):
        # Le dessin réel a lieu D'ABORD : un QR refusé par le garde-fou de
        # lisibilité (``LabelDataError``) n'est donc jamais compté comme dessiné.
        result = real_draw_qr(pdf, data, x, y, size, **kwargs)
        qr_calls.append(
            {
                "value": data,
                "x_mm": x / mm,
                "y_mm": y / mm,
                "w_mm": size / mm,
                "h_mm": size / mm,
                "validate": kwargs.get("validate", True),
            }
        )
        return result

    class SpyCode128(real_code128):
        def drawOn(self, canv, x, y):  # noqa: N802 - signature reportlab
            bar_calls.append(
                {
                    "value": self.value,
                    "x_mm": x / mm,
                    "y_mm": y / mm,
                    "w_mm": self.width / mm,
                    "h_mm": self.barHeight / mm,
                    "bar_width_mm": self.barWidth / mm,
                }
            )
            return super().drawOn(canv, x, y)

    monkeypatch.setattr(documents, "draw_qr", spy_draw_qr)
    monkeypatch.setattr(documents, "Code128", SpyCode128)
    return {"qr": qr_calls, "code128": bar_calls}


def _pdf(code_format, rows=None, fields=None, **kwargs):
    from app.domain.labels.documents import delivery_note_pdf

    return delivery_note_pdf(
        rows if rows is not None else _rows(),
        fields=fields or [],
        note_serial="PL000042",
        order_number="CMD-2026-118",
        generated_by="demo",
        generated_at="29/07/2026 10:00",
        code_format=code_format,
        **kwargs,
    )


# ---------------------------------------------------------------------------
# Vocabulaire du réglage
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value,expected",
    [
        ("qr", "qr"),
        ("code128", "code128"),
        ("none", "none"),
        ("  QR  ", "qr"),
        ("", "code128"),
        (None, "code128"),
        ("bogus", "code128"),
        ("qr128", "code128"),
        (42, "code128"),
    ],
)
def test_normalisation_du_reglage(value, expected):
    """Toute valeur hors des trois retenues retombe sur le défaut, sans lever.

    Défaut = ``code128`` (décision PO du 2026-07-29) : le réglage n'ayant jamais
    été posé en production, c'est cette valeur qui s'applique au déploiement.
    """

    from app.domain.constants import normalize_packing_list_code_format

    assert normalize_packing_list_code_format(value) == expected


# ---------------------------------------------------------------------------
# Un code par ligne, contenant EXACTEMENT le numéro de série
# ---------------------------------------------------------------------------


def test_un_code_qr_par_ligne_avec_la_serie_exacte(spies):
    _pdf("qr")

    assert [call["value"] for call in spies["qr"]] == list(SERIALS)
    assert spies["code128"] == []
    # Aucune URL, aucun préfixe, aucun séparateur : la valeur encodée EST la série.
    for call, serial in zip(spies["qr"], SERIALS):
        assert call["value"] == serial
        assert call["validate"] is True  # jamais de QR déclaré valide sans contrôle


def test_un_code128_par_ligne_avec_la_serie_exacte(spies):
    _pdf("code128")

    assert [call["value"] for call in spies["code128"]] == list(SERIALS)
    assert spies["qr"] == []


def test_none_ne_dessine_aucun_code(spies):
    _pdf("none")

    assert spies["qr"] == []
    assert spies["code128"] == []


def test_un_produit_bundle_porte_sa_propre_serie(spies):
    """``bundle_serial`` n'est qu'une colonne : le code encode LA SÉRIE PRODUIT."""

    rows = _rows(bundle_of={"IN-000002"})
    _pdf("qr", rows=rows)

    assert [call["value"] for call in spies["qr"]] == list(SERIALS)
    assert "BDL000004" not in [call["value"] for call in spies["qr"]]
    # la ligne concernée porte bien un bundle dans l'instantané (le test aurait
    # sinon vérifié un cas qui ne se présente pas)
    assert any(row["bundle_serial"] == "BDL000004" for row in rows)


# ---------------------------------------------------------------------------
# « none » = le document d'avant le lot ; réglage inconnu = le défaut
# ---------------------------------------------------------------------------


def test_none_rend_le_document_sans_bloc_code(invariant_pdf, monkeypatch):
    """``none`` emprunte EXACTEMENT le chemin de rendu d'avant le lot.

    Comparaison octet à octet avec le même document rendu en neutralisant la
    fabrique de bloc code : si le moindre décalage de mise en page subsistait
    quand aucun code n'est demandé, les octets différeraient.
    """

    from app.domain.labels import documents

    reference = _pdf("none")
    monkeypatch.setattr(documents, "_packing_list_row_code", lambda fmt, indent: None)
    assert _pdf("qr") == reference


@pytest.mark.parametrize("bogus", ["", "bogus", "QR-128", None, "  "])
def test_reglage_inconnu_repli_sur_le_defaut_sans_exception(invariant_pdf, bogus):
    """Un PDF d'expédition ne doit JAMAIS échouer à cause d'un réglage."""

    assert _pdf(bogus) == _pdf("code128")


def test_serie_tres_longue_reste_lisible_en_qr_mais_pas_en_code128(spies):
    """120 caractères : le QR tient encore, le Code 128 non — sans exception.

    Mesures : à 120 caractères le QR occupe 45 modules dans 12 mm, soit 0,267 mm
    par module — au-dessus du plancher d'impression. Le Code 128, lui, mesurerait
    plus de 300 mm à module constant : il n'est PAS dessiné (la série reste
    imprimée en texte dans sa colonne) plutôt que comprimé jusqu'à l'illisible.
    Le contrôle de série de l'application plafonne d'ailleurs à 100 caractères ;
    ce test couvre une donnée héritée d'un instantané.
    """

    rows = _rows(("X" * 120,))
    assert _pdf("qr", rows=rows)  # aucune exception
    assert _pdf("code128", rows=rows)
    assert [call["value"] for call in spies["qr"]] == ["X" * 120]
    assert spies["code128"] == []


def test_serie_absurde_ne_fait_pas_echouer_le_pdf(spies):
    """Au-delà d'environ 130 caractères, le QR descend sous le plancher.

    Le garde-fou de lisibilité de ``draw_qr`` lève alors, et le générateur
    renonce au code SANS propager : un PDF d'expédition ne doit jamais échouer.
    """

    rows = _rows(("X" * 150,))
    assert _pdf("qr", rows=rows)
    assert _pdf("code128", rows=rows)
    assert spies["qr"] == []
    assert spies["code128"] == []


def test_serie_vide_ne_dessine_pas_de_code(spies):
    rows = _rows(("IN-000001",))
    rows[0]["serial"] = ""
    _pdf("qr", rows=rows)
    _pdf("code128", rows=rows)

    assert spies["qr"] == []
    assert spies["code128"] == []


# ---------------------------------------------------------------------------
# Géométrie : aucun débordement à 0 / 1 / maximum de champs logistiques
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("field_count", [0, 1, 6])
@pytest.mark.parametrize("code_format", ["qr", "code128"])
def test_aucun_debordement_de_page_quel_que_soit_le_nombre_de_champs(
    spies, field_count, code_format
):
    """La boîte de chaque code reste dans les marges, page après page.

    Le nombre de produits (40) force plusieurs pages et donc plusieurs sauts de
    page : la ligne la plus basse de chaque page est exercée.
    """

    fields = _fields(field_count)
    rows = _rows(tuple(f"IN-{i:06d}" for i in range(1, 41)), field_ids=[f["id"] for f in fields])
    _pdf(code_format, rows=rows, fields=fields)

    calls = spies[code_format]
    assert len(calls) == 40  # un code par ligne produit, sur toutes les pages
    for call in calls:
        assert call["x_mm"] >= MARGIN_MM, call
        assert call["x_mm"] + call["w_mm"] <= PAGE_W_MM - MARGIN_MM, call
        assert call["y_mm"] >= MARGIN_MM, call
        assert call["y_mm"] + call["h_mm"] <= PAGE_H_MM - MARGIN_MM, call


@pytest.mark.parametrize("field_count", [0, 1, 6])
def test_les_colonnes_ne_dependent_ni_du_format_ni_des_champs(monkeypatch, field_count):
    """Le tableau est FIXE : ni le format de code, ni les champs ne l'élargissent.

    Le code passe sous la ligne, et les champs logistiques ne sont plus imprimés.
    Aucun débordement ni chevauchement de colonne n'est donc possible, quelle que
    soit la configuration. On capture les colonnes réellement transmises au
    moteur de rendu pour les trois formats et on les compare.
    """

    from app.domain.labels import documents

    captured: dict[str, list] = {}
    real_render = documents._render_grouped_document

    def spy(**kwargs):
        captured[kwargs["row_code"].__class__.__name__] = kwargs["columns"]
        return real_render(**kwargs)

    monkeypatch.setattr(documents, "_render_grouped_document", spy)
    fields = _fields(field_count)
    for code_format in ("qr", "code128", "none"):
        _pdf(code_format, fields=fields)

    assert len(captured) == 2  # « _RowCode » (qr + code128, identiques) et « NoneType »
    reference = next(iter(captured.values()))
    for columns in captured.values():
        assert columns == reference

    # Largeur documentée du tableau : 8 + 32 + 26 + 70 + 26 = 162 mm sur les
    # 180 mm utiles, quel que soit le nombre de champs logistiques.
    assert sum(col[2] for col in reference) == pytest.approx(162.0)


def test_le_tableau_ne_porte_que_les_informations_de_base():
    """Décision PO : le client ne reçoit que l'essentiel plus le code.

    Les champs logistiques configurables ne sont plus imprimés (ils restent
    saisis et conservés dans l'instantané), et le sous-ensemble quitte le tableau
    pour devenir le titre de séparation.
    """

    from app.domain.labels.documents import _delivery_columns

    keys = [col[0] for col in _delivery_columns()]
    assert keys == ["index", "serial", "reference_code", "reference_designation", "bundle_serial"]
    # Aucune colonne de champ logistique, même si on en passe.
    assert [col[0] for col in _delivery_columns(_fields(6))] == keys
    assert not any(key.startswith("v_") for key in keys)
    assert "sous_ensemble" not in keys


def test_les_produits_sont_separes_par_sous_ensemble(monkeypatch):
    """Plusieurs sous-ensembles dans une packing list ⇒ un bloc titré par sous-ensemble."""

    from app.domain.labels import documents

    captured = {}
    real_render = documents._render_grouped_document

    def spy(**kwargs):
        captured.update(kwargs)
        return real_render(**kwargs)

    monkeypatch.setattr(documents, "_render_grouped_document", spy)
    rows = _rows(sous_ensemble="Tete LED T4")
    rows[1]["sous_ensemble"] = "Base lampe EVE"
    rows[2]["sous_ensemble"] = ""  # donnée héritée : sous-ensemble non renseigné
    # La famille varie DANS un même sous-ensemble : si le regroupement se faisait
    # encore par famille, le document serait découpé autrement.
    rows[0]["product_family"] = "Famille A"
    rows[1]["product_family"] = "Famille B"
    _pdf("code128", rows=rows)

    assert captured["group_key"] == "sous_ensemble"
    assert captured["group_label"] == "Sous-ensemble"
    assert captured["group_fallback"] == "Sans sous-ensemble"


def test_le_code_reste_lisible_selon_les_planchers_d_impression(spies):
    """Taille de module ≥ 0,25 mm pour les deux formats (plancher d'impression)."""

    from app.domain.labels.geometry import MM as GEOM_MM
    from app.domain.labels.geometry import QR_MIN_MODULE_PT
    from app.domain.labels.qr import module_size_pt

    _pdf("qr")
    _pdf("code128")

    for call in spies["qr"]:
        assert call["w_mm"] >= 12.0  # côté minimal exigé par le cadrage
        module_mm = module_size_pt(call["value"], call["w_mm"] * mm) / GEOM_MM
        assert module_mm >= QR_MIN_MODULE_PT / GEOM_MM
    for call in spies["code128"]:
        assert call["bar_width_mm"] >= 0.25
        # Règle usuelle du 1D : hauteur ≥ 15 % de la longueur du symbole.
        assert call["h_mm"] >= 0.15 * call["w_mm"]


def test_un_code_par_ligne_meme_sur_plusieurs_familles(spies):
    """Le regroupement par famille ne fait perdre aucun code."""

    rows = _rows()
    rows[1]["product_family"] = "Base EVE"
    rows[2]["product_family"] = "Mat"
    _pdf("code128", rows=rows)

    assert [call["value"] for call in spies["code128"]] == list(SERIALS)


# ---------------------------------------------------------------------------
# En-tête du document : le client, jamais l'auteur
# ---------------------------------------------------------------------------


@pytest.fixture()
def meta_lines(monkeypatch):
    """Capture les lignes de méta-données transmises au moteur de rendu."""

    from app.domain.labels import documents

    captured: list[list[str]] = []
    real_render = documents._render_grouped_document

    def spy(**kwargs):
        captured.append(list(kwargs["meta_lines"]))
        return real_render(**kwargs)

    monkeypatch.setattr(documents, "_render_grouped_document", spy)
    return captured


def test_l_entete_porte_le_client_et_pas_l_auteur(meta_lines):
    _pdf("code128")

    lines = meta_lines[0]
    assert "Client : ETS MARTIN" in lines
    # Le client vient juste après le numéro de document : c'est l'information la
    # plus utile pour son destinataire.
    assert lines.index("Client : ETS MARTIN") == lines.index("Packing list : PL000042") + 1
    # L'auteur ne figure PLUS sur le document (il reste en base et au journal).
    assert not any("demo" in line for line in lines)
    assert not any(line.startswith("Genere par") for line in lines)
    # …mais la date d'émission, oui.
    assert "Emis le : 29/07/2026 10:00" in lines


def test_l_entete_liste_les_clients_quand_l_expedition_en_mele_plusieurs(meta_lines):
    rows = _rows()
    rows[1]["client"] = "SARL DUPONT"
    rows[2]["client"] = "ETS MARTIN"  # doublon : listé une seule fois
    _pdf("code128", rows=rows)

    assert "Clients : ETS MARTIN, SARL DUPONT" in meta_lines[0]


def test_l_entete_omet_la_ligne_client_pour_un_document_ancien(meta_lines):
    """Packing list émise avant l'ajout du client : aucune ligne « Client ».

    On ne va PAS chercher la valeur dans la fiche produit courante : ce serait
    injecter une donnée vivante dans un document figé.
    """

    rows = _rows()
    for row in rows:
        row.pop("client")
    _pdf("code128", rows=rows)

    assert not any(line.startswith("Client") for line in meta_lines[0])


def test_le_client_est_fige_dans_l_instantane_a_l_expedition(sqlite_session_factory):
    """``finaliser_bon_livraison`` enrichit les lignes — donc web ET mobile."""

    from app.core.security import hash_password
    from app.domain.constants import FINISHED_MANUFACTURING_STATUS, STOCK_LOCATION
    from app.domain.models import Product, User
    from app.domain.repositories import DeliveryNoteRepository

    from app.application.logistique import finaliser_bon_livraison

    db = sqlite_session_factory()
    try:
        user = User(username="logi", password_hash=hash_password("Sup3r-Secret-Pwd!"), role="admin")
        db.add(user)
        db.add(
            Product(
                serial="IN-000001",
                produit="Tete",
                statut=FINISHED_MANUFACTURING_STATUS,
                emplacement=STOCK_LOCATION,
                client="ETS MARTIN & FILS",
            )
        )
        db.commit()

        entries = [
            {
                "serial": "IN-000001",
                "product_family": "Tete T4",
                "sous_ensemble": "Tete LED",
                "reference_code": "TP458N",
                "reference_designation": "LED CCT",
                "bundle_serial": "",
                "values": {},
            }
        ]
        result = finaliser_bon_livraison(
            db, user, ["IN-000001"], "CMD-1", [], entries, [], []
        )
        assert result is not None
        note = DeliveryNoteRepository(db).find_by_serial(result[0])
        assert note["rows"][0]["client"] == "ETS MARTIN & FILS"
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Non-régression : étiquette produit L6008 et étiquette SAV J8165 inchangées
# ---------------------------------------------------------------------------


def test_l6008_et_j8165_inchangees_par_le_lot(invariant_pdf):
    """Les deux planches d'étiquettes ne connaissent pas le réglage de packing list.

    On les rend deux fois en changeant le réglage entre les deux : leurs octets
    sont identiques. Le QR du dossier SAV continue d'encoder l'URL À JETON, et
    jamais un numéro de série (acquis du LOT 4, anti-énumération).
    """

    from app.domain.labels import documents
    from app.domain.labels.renderer import serial_labels_pdf

    def url_for(serial):
        return f"https://exemple.test/p/jeton-{serial.lower()}"

    l6008_before = serial_labels_pdf(["IN-000001", "IN-000002"], url_for)
    j8165_before = documents.rma_label_pdf(
        "RMA-2026-000123", "ACME", ["IN-000001"], "https://exemple.test/r/jeton-opaque"
    )

    # Le réglage de la packing list est global : on le change entre les deux rendus.
    _pdf("code128")

    assert serial_labels_pdf(["IN-000001", "IN-000002"], url_for) == l6008_before
    assert (
        documents.rma_label_pdf(
            "RMA-2026-000123", "ACME", ["IN-000001"], "https://exemple.test/r/jeton-opaque"
        )
        == j8165_before
    )


def test_le_qr_du_dossier_sav_encode_toujours_l_url_a_jeton(spies):
    from app.domain.labels import documents

    documents.rma_label_pdf(
        "RMA-2026-000123", "ACME", ["IN-000001"], "https://exemple.test/r/jeton-opaque"
    )

    assert [call["value"] for call in spies["qr"]] == ["https://exemple.test/r/jeton-opaque"]
    assert spies["code128"] == []


def test_la_fiche_de_fin_de_fabrication_ne_porte_aucun_code(spies):
    """Le lot ne touche QUE la packing list : l'autre document A4 est inchangé."""

    from app.domain.labels.documents import manufacturing_finish_sheet_pdf

    manufacturing_finish_sheet_pdf(_rows(), sheet_serial="FAB000001")

    assert spies["qr"] == []
    assert spies["code128"] == []


# ---------------------------------------------------------------------------
# Réglage : repository
# ---------------------------------------------------------------------------


def _write_setting(db, value):
    """Pose la valeur BRUTE du réglage sans passer par l'upsert MySQL.

    ``AppSettingRepository.set`` s'appuie sur ``ON DUPLICATE KEY UPDATE``, propre
    à MySQL/MariaDB : les tests SQLite écrivent donc la ligne directement. Le
    chemin d'écriture réel est couvert plus bas, sur MariaDB.
    """

    from app.domain.constants import PACKING_LIST_CODE_FORMAT_SETTING
    from app.domain.models import AppSetting

    row = (
        db.query(AppSetting)
        .filter(AppSetting.setting_key == PACKING_LIST_CODE_FORMAT_SETTING)
        .first()
    )
    if row is None:
        db.add(AppSetting(setting_key=PACKING_LIST_CODE_FORMAT_SETTING, setting_value=value))
    else:
        row.setting_value = value
    db.commit()


def test_repository_defaut_quand_le_reglage_n_a_jamais_ete_pose(sqlite_session_factory):
    from app.domain.repositories import AppSettingRepository

    db = sqlite_session_factory()
    try:
        assert AppSettingRepository(db).packing_list_code_format() == "code128"
    finally:
        db.close()


@pytest.mark.parametrize(
    "stored,expected",
    [
        ("qr", "qr"),
        ("code128", "code128"),
        ("none", "none"),
        ("datamatrix", "code128"),
        ("", "code128"),
    ],
)
def test_repository_normalise_la_valeur_lue(sqlite_session_factory, stored, expected):
    """Base modifiée hors application : la lecture retombe sur le défaut."""

    from app.domain.repositories import AppSettingRepository

    db = sqlite_session_factory()
    try:
        _write_setting(db, stored)
        assert AppSettingRepository(db).packing_list_code_format() == expected
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Surface web : garde de permission et lecture AU RENDU
# ---------------------------------------------------------------------------


@pytest.fixture()
def factory(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")

    from app.domain.models import Base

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


def _seed_user(factory, username, role):
    from app.core.security import hash_password
    from app.domain.models import User

    password = "Sup3r-Secret-Pwd!"
    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role=role))
        db.commit()
    finally:
        db.close()
    return username, password


def _csrf(client, path="/"):
    match = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', client.get(path).text)
    return match.group(1) if match else ""


def _web_login(client, username, password):
    response = client.post(
        "/login",
        data={"username": username, "password": password, "csrf_token": _csrf(client)},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text


def _seed_note(factory):
    """Une packing list persistée (instantané figé) portant deux produits."""

    from app.domain.models import User
    from app.domain.repositories import DeliveryNoteRepository

    db = factory()
    try:
        user = db.query(User).first()
        note = DeliveryNoteRepository(db).create_from_entries(
            fields=[{"id": 1, "label": "Transporteur"}],
            entries=[
                {
                    "serial": serial,
                    "product_family": "Tete T4",
                    "sous_ensemble": "Tete LED",
                    "reference_code": "TP458N",
                    "reference_designation": "LED CCT",
                    "bundle_serial": "BDL000004" if serial == "IN-000002" else "",
                    "values": {"1": "DHL"},
                }
                for serial in ("IN-000001", "IN-000002")
            ],
            bundles=[{"serial": "BDL000004", "label": "Palette", "count": 1}],
            user=user,
            order_number="CMD-2026-118",
        )
        db.commit()
        return note.serial
    finally:
        db.close()


def _snapshot(factory, serial):
    from app.domain.repositories import DeliveryNoteRepository

    db = factory()
    try:
        note = DeliveryNoteRepository(db).find_by_serial(serial)
        return {
            "rows": note["rows"],
            "fields": note["fields"],
            "order_number": note["order_number"],
            "created_by": note["created_by"],
        }
    finally:
        db.close()


@pytest.mark.slow
def test_route_reglage_refuse_un_utilisateur_sans_reglages_modifier(client, factory):
    """Refus en SOUMISSION DIRECTE, pas seulement bouton masqué.

    Le rôle ``operateur`` détient ``logistique.expedier`` (il voit donc la page)
    mais pas ``reglages.modifier``.
    """

    from app.domain.repositories import AppSettingRepository

    username, password = _seed_user(factory, "operateur_logi", "operateur")
    _web_login(client, username, password)

    page = client.get("/logistique/bons-livraison")
    assert page.status_code == 200  # la page reste accessible
    assert "packing_list_code_format" not in page.text  # bloc masqué

    # Jeton CSRF valide, pris sur une page que ce rôle peut ouvrir : le refus
    # vient donc bien de la PERMISSION, pas d'un contrôle en amont.
    response = client.post(
        "/logistique/bons-livraison/code-format",
        data={"csrf_token": _csrf(client, "/logistique"), "packing_list_code_format": "none"},
        follow_redirects=False,
    )
    assert response.status_code == 403

    db = factory()
    try:
        assert AppSettingRepository(db).packing_list_code_format() == "code128"  # inchangé
    finally:
        db.close()


@pytest.mark.slow
def test_route_reglage_exige_le_csrf(client, factory):
    username, password = _seed_user(factory, "admin_logi", "admin")
    _web_login(client, username, password)

    response = client.post(
        "/logistique/bons-livraison/code-format",
        data={"packing_list_code_format": "none"},
        follow_redirects=False,
    )
    assert response.status_code == 419


@pytest.mark.slow
def test_le_bloc_de_reglage_s_affiche_pour_un_utilisateur_habilite(client, factory):
    username, password = _seed_user(factory, "admin_logi", "admin")
    _web_login(client, username, password)

    page = client.get("/logistique/bons-livraison")
    assert page.status_code == 200
    assert "packing_list_code_format" in page.text
    assert 'action="/logistique/bons-livraison/code-format"' in page.text


@pytest.mark.slow
def test_le_reglage_est_lu_au_rendu_et_le_contenu_metier_reste_fige(client, factory):
    """Décision de cadrage : format vivant, contenu figé.

    On télécharge la MÊME packing list avant et après un changement de réglage :
    les octets diffèrent (la mise en forme suit le réglage courant) alors que
    l'instantané — produits, champs, commande, auteur — est identique.
    """

    username, password = _seed_user(factory, "admin_logi", "admin")
    _web_login(client, username, password)
    note_serial = _seed_note(factory)
    snapshot_before = _snapshot(factory, note_serial)

    first = client.get(f"/logistique/delivery-note/{note_serial}.pdf")
    assert first.status_code == 200
    assert first.headers["content-type"] == "application/pdf"
    # Renommage : le fichier téléchargé ne s'appelle plus « bon-livraison-… ».
    assert f'filename="packing-list-{note_serial}.pdf"' in first.headers["content-disposition"]

    db = factory()
    try:
        _write_setting(db, "none")
    finally:
        db.close()

    second = client.get(f"/logistique/delivery-note/{note_serial}.pdf")
    assert second.status_code == 200
    assert second.content != first.content  # le format a suivi le réglage
    assert len(second.content) < len(first.content)  # « none » = document sans code

    # …et l'instantané n'a pas bougé d'un iota.
    assert _snapshot(factory, note_serial) == snapshot_before


@pytest.mark.slow
def test_les_trois_formats_produisent_un_pdf_par_la_route(client, factory):
    username, password = _seed_user(factory, "admin_logi", "admin")
    _web_login(client, username, password)
    note_serial = _seed_note(factory)

    sizes = {}
    for value in ("qr", "code128", "none"):
        db = factory()
        try:
            _write_setting(db, value)
        finally:
            db.close()
        response = client.get(f"/logistique/delivery-note/{note_serial}.pdf")
        assert response.status_code == 200
        assert response.content.startswith(b"%PDF")
        sizes[value] = len(response.content)

    # Trois documents distincts, le plus léger étant celui sans code.
    assert len(set(sizes.values())) == 3
    assert sizes["none"] == min(sizes.values())


# ---------------------------------------------------------------------------
# Écriture réelle du réglage : upsert MySQL, donc MariaDB (conteneur de test)
# ---------------------------------------------------------------------------


@pytest.fixture()
def mariadb_client(mariadb_engine):
    """TestClient branché sur le conteneur MariaDB, tables du réglage nettoyées."""

    from sqlalchemy import text
    from sqlalchemy.orm import sessionmaker

    from app.core.database import get_db

    with mariadb_engine.begin() as conn:
        conn.execute(text("DELETE FROM app_settings WHERE setting_key = 'packing_list_code_format'"))
        conn.execute(text("DELETE FROM users WHERE username = 'admin_reglage_pl'"))

    factory = sessionmaker(bind=mariadb_engine, autoflush=False, expire_on_commit=False)
    main = importlib.import_module("app.main")

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(main.app, client=("127.0.0.1", 50000)), factory
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        with mariadb_engine.begin() as conn:
            conn.execute(
                text("DELETE FROM app_settings WHERE setting_key = 'packing_list_code_format'")
            )
            conn.execute(text("DELETE FROM users WHERE username = 'admin_reglage_pl'"))


def test_la_route_enregistre_reellement_le_reglage(mariadb_client):
    """Chemin d'écriture complet (upsert MySQL) : première pose PUIS mise à jour."""

    from app.domain.repositories import AppSettingRepository

    client, factory = mariadb_client
    username, password = _seed_user(factory, "admin_reglage_pl", "admin")
    _web_login(client, username, password)

    for value in ("code128", "none", "qr"):
        response = client.post(
            "/logistique/bons-livraison/code-format",
            data={
                "csrf_token": _csrf(client, "/logistique/bons-livraison"),
                "packing_list_code_format": value,
            },
            follow_redirects=False,
        )
        assert response.status_code == 303
        db = factory()
        try:
            assert AppSettingRepository(db).packing_list_code_format() == value
        finally:
            db.close()

    # Valeur contrefaite : normalisée à l'écriture, jamais stockée telle quelle.
    response = client.post(
        "/logistique/bons-livraison/code-format",
        data={
            "csrf_token": _csrf(client, "/logistique/bons-livraison"),
            "packing_list_code_format": "datamatrix",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    db = factory()
    try:
        from app.domain.constants import PACKING_LIST_CODE_FORMAT_SETTING

        assert AppSettingRepository(db).get(PACKING_LIST_CODE_FORMAT_SETTING) == "code128"
    finally:
        db.close()
