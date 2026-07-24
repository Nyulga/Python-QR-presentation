"""Cas d'usage SAV / RMA (lot S2) : couche application, vérifiée par pytest.

Le lot S2 n'expose NI route NI template (S3/S6) : il se vérifie entièrement en
session DB. Ces tests couvrent (brief §9) :
  - le cycle de vie complet (create → items → transitions → close), horodatages,
    événements émis, statut produit ``SAV`` puis RESTAURÉ ;
  - la résolution obligatoire à la clôture, la réouverture, l'annulation ;
  - **le cas piégeux §5** (même série sur deux dossiers actifs) — le test qui
    fait foi sur l'intégration du statut produit ;
  - les contraintes d'item (sans identifiant, doublon de série) ;
  - le vocabulaire (statut/priorité/origine/résolution/visibilité/kind) ;
  - les pièces jointes (magic bytes, taille, quota, suppression logique) ;
  - les commentaires (visibilité, suppression logique) ;
  - la conversion d'une demande publique ``/sav`` ;
  - la transactionnalité (une erreur en cours de clôture ne laisse rien à moitié).

Niveau SQLite (rapide, sans Docker) : les 5 tables ``rma_*`` + ``Serial_Number``
+ ``logs_produits`` suffisent à exercer toute la logique applicative, y compris
l'intégration du statut produit.
"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.application.rma import (
    add_attachment,
    add_comment,
    add_item,
    assign_case,
    cancel_case,
    close_case,
    convert_demande_to_case,
    create_case,
    delete_attachment,
    delete_comment,
    diagnose_item,
    receive_item,
    remove_item,
    reopen_case,
    transition_status,
    update_case,
)
from app.application.rma import product_status as product_status_module
from app.core.config import get_settings
from app.domain.constants import SAV_STATUS
from app.domain.models import (
    Base,
    Client,
    Product,
    ProductLog,
    RmaAttachment,
    RmaComment,
    SavRequest,
    User,
)
from app.domain.repositories.rma import RmaRepository
from app.domain.rma import constants
from app.domain.rma.errors import (
    AttachmentValidationError,
    CaseNotEditableError,
    DemandeNotFoundError,
    DuplicateItemSerialError,
    InvalidRmaValueError,
    ItemIdentifierRequiredError,
    ResolutionRequiredError,
)

# --- Contenus binaires de test (magic bytes réels) --------------------------
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 32
PDF_BYTES = b"%PDF-1.4\n" + b"x" * 32
JUNK_BYTES = b"ceci-n-est-ni-une-image-ni-un-pdf"

_INITIAL_PRODUCT_STATUS = "En stock"


# ---------------------------------------------------------------------------
# Fixtures SQLite
# ---------------------------------------------------------------------------
@pytest.fixture()
def sqlite_factory():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()


@pytest.fixture()
def db(sqlite_factory):
    session = sqlite_factory()
    yield session
    session.rollback()
    session.close()


@pytest.fixture()
def user(db) -> User:
    row = User(username="tech", password_hash="x", role="admin")
    db.add(row)
    db.flush()
    return row


@pytest.fixture()
def client(db) -> Client:
    row = Client(nom="Client SAV")
    db.add(row)
    db.flush()
    return row


@pytest.fixture()
def product(db) -> Product:
    row = Product(serial="SN0001", produit="Luminaire", statut=_INITIAL_PRODUCT_STATUS)
    db.add(row)
    db.flush()
    return row


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    """Isole le cache de ``get_settings`` : un test qui surcharge un plafond via
    l'environnement ne doit pas contaminer les suivants."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _new_case(db, user, client, **kwargs):
    kwargs.setdefault("year", 2026)
    return create_case(db, user, client_id=client.id, client_name=client.nom, **kwargs)


def _event_types(db, case_id):
    return [e.event_type for e in RmaRepository(db).events_of(case_id)]


def _drive_to_ready(db, user, case):
    """Amène un dossier OPEN jusqu'à READY_TO_RETURN (état clôturable)."""
    transition_status(db, user, case, constants.STATUS_RECEIVED)
    transition_status(db, user, case, constants.STATUS_UNDER_DIAGNOSIS)
    transition_status(db, user, case, constants.STATUS_READY_TO_RETURN)


def _product_status(db, serial):
    return db.execute(select(Product.statut).where(Product.serial == serial)).scalar_one()


# ---------------------------------------------------------------------------
# 1) Cycle de vie complet + statut produit restauré
# ---------------------------------------------------------------------------
def test_cycle_de_vie_complet(db, user, client, product):
    case = _new_case(db, user, client)  # DRAFT par défaut
    assert case.status == constants.STATUS_DRAFT
    assert case.opened_at is None
    assert case.rma_number == "RMA-2026-000001"

    item = add_item(db, user, case, serial="sn0001", declared_fault="Ne s'allume plus")
    # Le produit passe en SAV, le vrai statut antérieur est mémorisé.
    assert _product_status(db, "SN0001") == SAV_STATUS
    assert item.previous_product_status == _INITIAL_PRODUCT_STATUS
    assert item.serial_normalized == "SN0001"
    assert item.product_id == product.id

    transition_status(db, user, case, constants.STATUS_OPEN)
    assert case.status == constants.STATUS_OPEN
    assert case.opened_at is not None

    transition_status(db, user, case, constants.STATUS_RECEIVED)
    assert case.received_at is not None
    receive_item(db, user, case, item, cosmetic_state="Rayures", accessories="Télécommande")
    assert item.received_at is not None
    assert item.cosmetic_state == "Rayures"

    transition_status(db, user, case, constants.STATUS_UNDER_DIAGNOSIS)
    diagnose_item(db, user, case, item, diagnosis="Alim HS", action_taken="Alim remplacée",
                  result="OK", technician=user)
    assert item.diagnosis == "Alim HS"
    assert item.technician_username == "tech"

    transition_status(db, user, case, constants.STATUS_READY_TO_RETURN)
    close_case(db, user, case, resolution=constants.RESOLUTION_REPAIRED)
    assert case.status == constants.STATUS_CLOSED
    assert case.closed_at is not None
    assert case.resolution == constants.RESOLUTION_REPAIRED

    # Restauration du statut produit à la clôture (plus aucun dossier actif).
    assert _product_status(db, "SN0001") == _INITIAL_PRODUCT_STATUS

    types = _event_types(db, case.id)
    for attendu in (
        constants.EVENT_CASE_CREATED,
        constants.EVENT_ITEM_ADDED,
        constants.EVENT_STATUS_CHANGED,
        constants.EVENT_ITEM_RECEIVED,
        constants.EVENT_ITEM_DIAGNOSED,
        constants.EVENT_CASE_CLOSED,
    ):
        assert attendu in types
    # Le journal PRODUIT trace l'aller (SAV) puis le retour (restauration).
    logs = db.execute(select(ProductLog).where(ProductLog.serial == "SN0001")).scalars().all()
    reasons = [
        (log.nouvelle_valeur or "") for log in logs if log.action == "status_changed"
    ]
    assert any(product_status_module.REASON_OPEN in r for r in reasons)
    assert any(product_status_module.REASON_CLOSE in r for r in reasons)


def test_creation_directe_en_open_pose_opened_at(db, user, client):
    case = _new_case(db, user, client, status=constants.STATUS_OPEN)
    assert case.status == constants.STATUS_OPEN
    assert case.opened_at is not None


# ---------------------------------------------------------------------------
# 2) Résolution obligatoire, réouverture, annulation
# ---------------------------------------------------------------------------
def test_cloture_sans_resolution_refusee(db, user, client, product):
    case = _new_case(db, user, client, status=constants.STATUS_OPEN)
    add_item(db, user, case, serial="SN0001")
    _drive_to_ready(db, user, case)
    with pytest.raises(ResolutionRequiredError):
        close_case(db, user, case, resolution="")
    # Le dossier n'a pas bougé, le produit reste en SAV.
    assert case.status == constants.STATUS_READY_TO_RETURN
    assert _product_status(db, "SN0001") == SAV_STATUS


def test_reouverture_efface_resolution_et_re_sav(db, user, client, product):
    case = _new_case(db, user, client, status=constants.STATUS_OPEN)
    add_item(db, user, case, serial="SN0001")
    _drive_to_ready(db, user, case)
    close_case(db, user, case, resolution=constants.RESOLUTION_REPAIRED)
    assert _product_status(db, "SN0001") == _INITIAL_PRODUCT_STATUS

    reopen_case(db, user, case)
    assert case.status == constants.STATUS_UNDER_DIAGNOSIS
    assert case.resolution is None
    assert case.closed_at is None
    # Le dossier redevient actif : le produit repasse en SAV.
    assert _product_status(db, "SN0001") == SAV_STATUS
    assert constants.EVENT_CASE_REOPENED in _event_types(db, case.id)


def test_annulation_depuis_un_statut_intermediaire_restaure(db, user, client, product):
    case = _new_case(db, user, client, status=constants.STATUS_OPEN)
    add_item(db, user, case, serial="SN0001")
    transition_status(db, user, case, constants.STATUS_RECEIVED)
    cancel_case(db, user, case)
    assert case.status == constants.STATUS_CANCELLED
    assert _product_status(db, "SN0001") == _INITIAL_PRODUCT_STATUS
    assert constants.EVENT_CASE_CANCELLED in _event_types(db, case.id)


def test_dossier_terminal_non_editable(db, user, client):
    case = _new_case(db, user, client, status=constants.STATUS_OPEN)
    cancel_case(db, user, case)
    with pytest.raises(CaseNotEditableError):
        update_case(db, user, case, priority=constants.PRIORITY_HIGH)
    with pytest.raises(CaseNotEditableError):
        add_item(db, user, case, serial="SN9999")


# ---------------------------------------------------------------------------
# 3) LE cas piégeux §5 — même série sur DEUX dossiers actifs
# ---------------------------------------------------------------------------
def test_cas_piegeux_meme_serie_deux_dossiers_actifs(db, user, client, product):
    # Dossier A prend en charge le produit : "En stock" -> SAV, antérieur mémorisé.
    case_a = _new_case(db, user, client, status=constants.STATUS_OPEN)
    item_a = add_item(db, user, case_a, serial="SN0001")
    assert item_a.previous_product_status == _INITIAL_PRODUCT_STATUS
    assert _product_status(db, "SN0001") == SAV_STATUS

    # Dossier B ajoute la MÊME série alors que le produit est déjà en SAV :
    # on NE mémorise PAS "SAV" mais le vrai antérieur propagé depuis A.
    case_b = _new_case(db, user, client, status=constants.STATUS_OPEN)
    item_b = add_item(db, user, case_b, serial="SN0001")
    assert item_b.previous_product_status == _INITIAL_PRODUCT_STATUS
    assert item_b.previous_product_status != SAV_STATUS

    # Clôture du 1er : le produit reste SAV (retenu par le 2e, encore actif).
    _drive_to_ready(db, user, case_a)
    close_case(db, user, case_a, resolution=constants.RESOLUTION_NO_FAULT_FOUND)
    assert _product_status(db, "SN0001") == SAV_STATUS

    # Clôture du 2e : plus aucun dossier actif -> restauration au VRAI statut.
    _drive_to_ready(db, user, case_b)
    close_case(db, user, case_b, resolution=constants.RESOLUTION_REPAIRED)
    assert _product_status(db, "SN0001") == _INITIAL_PRODUCT_STATUS


def test_retrait_item_restaure_ou_maintient(db, user, client, product):
    # Un seul dossier : retirer l'item restaure le produit.
    case = _new_case(db, user, client, status=constants.STATUS_OPEN)
    item = add_item(db, user, case, serial="SN0001")
    assert _product_status(db, "SN0001") == SAV_STATUS
    remove_item(db, user, case, item)
    assert _product_status(db, "SN0001") == _INITIAL_PRODUCT_STATUS
    assert RmaRepository(db).items_of(case.id) == []
    assert constants.EVENT_ITEM_REMOVED in _event_types(db, case.id)


def test_previous_status_jamais_sav_meme_si_produit_deja_sav_hors_rma(db, user, client):
    # Produit déjà en SAV SANS dossier RMA (p.ex. retour SAV mobile) : à l'ajout,
    # on ne peut pas deviner l'antérieur -> on mémorise None, jamais "SAV".
    prod = Product(serial="SN0002", produit="Lampe", statut=SAV_STATUS)
    db.add(prod)
    db.flush()
    case = _new_case(db, user, client, status=constants.STATUS_OPEN)
    item = add_item(db, user, case, serial="SN0002")
    assert item.previous_product_status is None
    # Clôture : rien de fiable à restaurer -> le produit reste en SAV (jamais forcé).
    _drive_to_ready(db, user, case)
    close_case(db, user, case, resolution=constants.RESOLUTION_UNREPAIRABLE)
    assert _product_status(db, "SN0002") == SAV_STATUS


# ---------------------------------------------------------------------------
# 4) Contraintes d'item
# ---------------------------------------------------------------------------
def test_item_sans_identifiant_refuse(db, user, client):
    case = _new_case(db, user, client, status=constants.STATUS_OPEN)
    with pytest.raises(ItemIdentifierRequiredError):
        add_item(db, user, case, declared_fault="pièce anonyme")


def test_doublon_de_serie_erreur_metier_propre(db, user, client, product):
    case = _new_case(db, user, client, status=constants.STATUS_OPEN)
    add_item(db, user, case, serial="SN0001")
    # Erreur métier claire AVANT le flush, pas d'IntegrityError brute.
    with pytest.raises(DuplicateItemSerialError):
        add_item(db, user, case, serial="sn0001")


def test_item_sans_fiche_produit_accepte_par_serie_libre(db, user, client):
    case = _new_case(db, user, client, status=constants.STATUS_OPEN)
    item = add_item(db, user, case, serial="INCONNU-123", declared_fault="retour non identifié")
    assert item.serial_normalized == "INCONNU-123"
    assert item.product_id is None
    assert item.previous_product_status is None  # aucun produit à engager


# ---------------------------------------------------------------------------
# 5) Vocabulaire (rejet AVANT persistance)
# ---------------------------------------------------------------------------
def test_vocabulaire_creation(db, user, client):
    with pytest.raises(InvalidRmaValueError):
        _new_case(db, user, client, priority="ENORME")
    with pytest.raises(InvalidRmaValueError):
        _new_case(db, user, client, origin="PIGEON_VOYAGEUR")
    with pytest.raises(InvalidRmaValueError):
        _new_case(db, user, client, status=constants.STATUS_RECEIVED)  # pas un statut initial


def test_vocabulaire_client_obligatoire(db, user):
    with pytest.raises(InvalidRmaValueError):
        create_case(db, user, client_id=0, client_name="", year=2026)


def test_vocabulaire_update_close_comment(db, user, client, product):
    case = _new_case(db, user, client, status=constants.STATUS_OPEN)
    with pytest.raises(InvalidRmaValueError):
        update_case(db, user, case, priority="MAX")
    add_item(db, user, case, serial="SN0001")
    _drive_to_ready(db, user, case)
    with pytest.raises(InvalidRmaValueError):
        close_case(db, user, case, resolution="MAGIE")
    with pytest.raises(InvalidRmaValueError):
        add_comment(db, user, case, content="x", visibility="secret")


# ---------------------------------------------------------------------------
# 6) Pièces jointes
# ---------------------------------------------------------------------------
def test_piece_jointe_image_valide_acceptee(db, user, client):
    case = _new_case(db, user, client)
    att = add_attachment(db, user, case, content=PNG_BYTES,
                         kind=constants.ATTACHMENT_KIND_PHOTO, filename="photo.png")
    assert att.content_type == "image/png"
    assert att.size_bytes == len(PNG_BYTES)
    att2 = add_attachment(db, user, case, content=JPEG_BYTES,
                          kind=constants.ATTACHMENT_KIND_PHOTO)
    assert att2.content_type == "image/jpeg"


def test_piece_jointe_pdf_valide_acceptee(db, user, client):
    case = _new_case(db, user, client)
    att = add_attachment(db, user, case, content=PDF_BYTES,
                         kind=constants.ATTACHMENT_KIND_DOCUMENT, filename="rapport.pdf")
    assert att.content_type == "application/pdf"


def test_piece_jointe_contenu_invalide_refuse(db, user, client):
    case = _new_case(db, user, client)
    with pytest.raises(AttachmentValidationError):
        add_attachment(db, user, case, content=JUNK_BYTES, kind=constants.ATTACHMENT_KIND_PHOTO)
    with pytest.raises(AttachmentValidationError):
        add_attachment(db, user, case, content=JUNK_BYTES, kind=constants.ATTACHMENT_KIND_DOCUMENT)
    with pytest.raises(AttachmentValidationError):
        add_attachment(db, user, case, content=b"", kind=constants.ATTACHMENT_KIND_PHOTO)


def test_piece_jointe_hors_taille_refuse(db, user, client, monkeypatch):
    monkeypatch.setenv("APSYS_RMA_ATTACHMENT_MAX_BYTES", "16")
    get_settings.cache_clear()
    case = _new_case(db, user, client)
    with pytest.raises(AttachmentValidationError):
        add_attachment(db, user, case, content=PNG_BYTES, kind=constants.ATTACHMENT_KIND_PHOTO)


def test_piece_jointe_quota_par_dossier(db, user, client, monkeypatch):
    monkeypatch.setenv("APSYS_RMA_MAX_ATTACHMENTS_PER_CASE", "2")
    get_settings.cache_clear()
    case = _new_case(db, user, client)
    add_attachment(db, user, case, content=PNG_BYTES, kind=constants.ATTACHMENT_KIND_PHOTO)
    add_attachment(db, user, case, content=PDF_BYTES, kind=constants.ATTACHMENT_KIND_DOCUMENT)
    with pytest.raises(AttachmentValidationError):
        add_attachment(db, user, case, content=JPEG_BYTES, kind=constants.ATTACHMENT_KIND_PHOTO)


def test_piece_jointe_suppression_logique_conserve_le_binaire(db, user, client):
    case = _new_case(db, user, client)
    att = add_attachment(db, user, case, content=PNG_BYTES, kind=constants.ATTACHMENT_KIND_PHOTO)
    delete_attachment(db, user, case, att)
    assert RmaRepository(db).attachments_of(case.id) == []
    # Le binaire est toujours là (preuve d'un dossier SAV).
    stored = db.get(RmaAttachment, att.id)
    assert stored.deleted_at is not None
    assert stored.content == PNG_BYTES
    assert constants.EVENT_ATTACHMENT_REMOVED in _event_types(db, case.id)


# ---------------------------------------------------------------------------
# 7) Commentaires
# ---------------------------------------------------------------------------
def test_commentaires_visibilite_et_suppression_logique(db, user, client):
    case = _new_case(db, user, client)
    interne = add_comment(db, user, case, content="Diag interne", visibility=constants.VISIBILITY_INTERNAL)
    public = add_comment(db, user, case, content="Bonjour", visibility=constants.VISIBILITY_CUSTOMER)
    assert interne.visibility == constants.VISIBILITY_INTERNAL
    assert public.visibility == constants.VISIBILITY_CUSTOMER

    delete_comment(db, user, case, interne)
    restants = RmaRepository(db).comments_of(case.id)
    assert [c.id for c in restants] == [public.id]
    # Le commentaire supprimé reste en base (suppression logique).
    assert db.get(RmaComment, interne.id).deleted_at is not None


# ---------------------------------------------------------------------------
# 8) Conversion d'une demande publique /sav
# ---------------------------------------------------------------------------
def test_conversion_demande_en_dossier(db, user, client, product):
    demande = SavRequest(serial="SN0001", nom="Jean", email="jean@example.test",
                         probleme="Écran cassé", statut="nouvelle")
    db.add(demande)
    db.flush()

    case = convert_demande_to_case(db, user, demande.id,
                                   client_id=client.id, client_name=client.nom, year=2026)
    assert case.origin == constants.ORIGIN_PUBLIC_FORM
    assert case.demande_sav_id == demande.id
    assert case.description == "Écran cassé"
    # La demande passe en cours.
    assert db.get(SavRequest, demande.id).statut == "en_cours"
    # La série de la demande devient un item (produit engagé en SAV).
    items = RmaRepository(db).items_of(case.id)
    assert len(items) == 1
    assert items[0].serial_normalized == "SN0001"
    assert _product_status(db, "SN0001") == SAV_STATUS


def test_conversion_demande_introuvable(db, user, client):
    with pytest.raises(DemandeNotFoundError):
        convert_demande_to_case(db, user, 999, client_id=client.id, client_name=client.nom)


# ---------------------------------------------------------------------------
# 9) Affectation
# ---------------------------------------------------------------------------
def test_affectation_et_desaffectation(db, user, client):
    case = _new_case(db, user, client, status=constants.STATUS_OPEN)
    assign_case(db, user, case, user)
    assert case.assignee_user_id == user.id
    assert case.assignee_username == "tech"
    assign_case(db, user, case, None)
    assert case.assignee_user_id is None
    assert constants.EVENT_ASSIGNED in _event_types(db, case.id)


# ---------------------------------------------------------------------------
# 10) Transactionnalité — une erreur en cours de clôture ne laisse rien à moitié
# ---------------------------------------------------------------------------
def test_cloture_en_erreur_rollback_total(db, user, client, product, monkeypatch):
    case = _new_case(db, user, client, status=constants.STATUS_OPEN)
    add_item(db, user, case, serial="SN0001")
    _drive_to_ready(db, user, case)
    assert _product_status(db, "SN0001") == SAV_STATUS

    def boom(*args, **kwargs):
        raise RuntimeError("panne simulée pendant la restauration produit")

    monkeypatch.setattr(product_status_module, "restore_or_hold_product", boom)
    with pytest.raises(RuntimeError):
        close_case(db, user, case, resolution=constants.RESOLUTION_REPAIRED)

    # Rollback total : ni le dossier ni le produit n'ont bougé.
    db.expire_all()
    assert case.status == constants.STATUS_READY_TO_RETURN
    assert case.resolution is None
    assert case.closed_at is None
    assert _product_status(db, "SN0001") == SAV_STATUS
