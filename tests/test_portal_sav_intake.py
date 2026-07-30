"""RELÈVE de la boîte aux lettres SAV du portail → ``demandes_sav`` (lot S8).

Le geste qui traverse la frontière entre les DEUX bases, et sa promesse
centrale. Base principale RÉELLE (SQLite en mémoire, schéma des modèles) ; boîte
portail = le fake ``FakeSavRequestRepository`` (sémantique miroir du SQL, cf. son
docstring — la sérialisation sous concurrence RÉELLE est prouvée par
``tests/test_portal_sav_intake_mariadb.py``).

Couverture (brief S8 §5) :
- une demande relevée crée UNE ligne ``demandes_sav`` au statut ``nouvelle`` et
  passe ``collected`` côté portail ;
- relancer la relève ne duplique RIEN (idempotence) ;
- ⚠️ ÉCHEC AU MILIEU : le processus meurt entre l'écriture principale (commitée)
  et le marquage portail → la relance retrouve sa ligne au lieu d'en créer une
  seconde, puis termine le marquage. C'est le comportement décidé au §3.3, et il
  est testé ici ;
- échec de l'écriture PRINCIPALE → demande laissée ``pending``, aucune ligne
  partielle ;
- ⛔ **D9 : à AUCUN moment du parcours un ``RmaCase`` n'est créé** — écrit comme
  un test explicite, c'est la promesse centrale du lot ;
- anti-double-conversion : deux conversions de la même demande ⇒ UN SEUL dossier ;
- photos : recopiées INTACTES en pièces jointes À LA CONVERSION, idempotence
  comprise ;
- base portail NON configurée ⇒ état neutre, aucune exception ;
- journal (P-3) : une entrée ``logs_produits`` à la relève.
"""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.application.rma.portal_intake import (
    LOG_ACTION_COLLECTED,
    collect_portal_sav_requests,
    portal_photo_content,
    portal_photo_counts,
    portal_photos_for_demande,
    transfer_portal_photos_to_case,
)
from app.domain.models import (
    Base,
    Client,
    ProductLog,
    RmaAttachment,
    RmaCase,
    SavRequest,
    User,
)
from app.domain.portal.entities import PortalSavRequestDraft, PortalSavRequestPhoto
from portal_fakes import FakeSavRequestRepository, FakeSavRequestSequence

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 128
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 128
SERIAL = "MUZA-000189"
SUBMITTED = datetime(2026, 7, 29, 10, 30, 0)


@pytest.fixture()
def factory():
    """Base PRINCIPALE réelle (SQLite en mémoire, schéma complet des modèles)."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()


@pytest.fixture()
def db(factory):
    session = factory()
    yield session
    session.close()


def make_box(*, photos: tuple[bytes, ...] = (), submitted: datetime = SUBMITTED):
    """Boîte portail contenant UNE demande ``pending`` (avec ou sans photos)."""
    box = FakeSavRequestRepository()
    box.deposit(
        PortalSavRequestDraft(
            public_key="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
            organization_id=1,
            account_id=7,
            portal_asset_id="bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
            normalized_serial=SERIAL,
            contact_name="Jean Client",
            contact_email="jean@example.test",
            contact_phone="+33 6 01 02 03 04",
            problem_description="Le driver ne s'allume plus depuis la mise en service.",
            submitted_at=submitted,
            photos=tuple(
                PortalSavRequestPhoto(
                    id=0,
                    request_id=0,
                    content=content,
                    content_type="image/png" if content.startswith(b"\x89PNG") else "image/jpeg",
                    size_bytes=len(content),
                    original_filename=f"photo-{index}.png",
                )
                for index, content in enumerate(photos)
            ),
        )
    )
    return box


def count_demandes(db) -> int:
    return int(db.scalar(select(func.count()).select_from(SavRequest)) or 0)


def count_cases(db) -> int:
    return int(db.scalar(select(func.count()).select_from(RmaCase)) or 0)


def seed_user(db) -> User:
    user = User(username="agent", password_hash="x", role="admin")
    db.add(user)
    db.commit()
    return user


def seed_client(db, nom="ACME") -> Client:
    row = Client(nom=nom)
    db.add(row)
    db.commit()
    return row


# ---------------------------------------------------------------------------
# Relève nominale
# ---------------------------------------------------------------------------


def test_releve_cree_une_ligne_nouvelle_et_marque_collected(db):
    box = make_box()
    summary = collect_portal_sav_requests(db, requests_repository=box)

    assert (summary.collected, summary.skipped, summary.failed) == (1, 0, 0)
    demandes = list(db.scalars(select(SavRequest)))
    assert len(demandes) == 1
    demande = demandes[0]
    # ⛔ D9 : statut « nouvelle », rien de plus. La demande attend un humain.
    assert demande.statut == "nouvelle"
    assert demande.serial == SERIAL
    assert demande.nom == "Jean Client"
    assert demande.email == "jean@example.test"
    assert demande.telephone == "+33 6 01 02 03 04"
    assert "driver" in demande.probleme
    # L'horodatage est celui du DÉPÔT côté client, pas celui de la relève : une
    # demande ne doit pas sembler arrivée quand l'intranet a regardé sa boîte.
    assert demande.created_at == SUBMITTED

    row = box.rows[1]
    assert row["collect_state"] == "collected"
    assert row["collected_demande_id"] == demande.id
    assert row["collected_at"] is not None


def test_releve_ecrit_une_entree_de_journal(db):
    """P-3 : une entrée de journal à la relève, dans la MÊME transaction."""
    box = make_box(photos=(PNG,))
    collect_portal_sav_requests(db, requests_repository=box)

    logs = list(db.scalars(select(ProductLog).where(ProductLog.action == LOG_ACTION_COLLECTED)))
    assert len(logs) == 1
    assert logs[0].serial == SERIAL
    assert "portal_request_key" in (logs[0].nouvelle_valeur or "")
    # Aucune coordonnée client dans le journal produit (consulté largement).
    assert "jean@example.test" not in (logs[0].nouvelle_valeur or "")


def test_releve_relancee_ne_duplique_rien(db):
    """IDEMPOTENCE : rejouer la relève ne recrée ni ne re-marque rien."""
    box = make_box()
    assert collect_portal_sav_requests(db, requests_repository=box).collected == 1
    second = collect_portal_sav_requests(db, requests_repository=box)
    assert second.collected == 0
    assert count_demandes(db) == 1


def test_releve_de_plusieurs_demandes_en_un_passage(db):
    box = make_box()
    box.deposit(
        PortalSavRequestDraft(
            public_key="cccccccc-cccc-4ccc-8ccc-cccccccccccc",
            organization_id=1,
            account_id=7,
            portal_asset_id="dddddddd-dddd-4ddd-8ddd-dddddddddddd",
            normalized_serial="MUZA-000190",
            contact_name="Jean Client",
            contact_email="jean@example.test",
            contact_phone=None,
            problem_description="Second appareil hors service, meme symptome.",
            submitted_at=datetime(2026, 7, 29, 11, 0, 0),
        )
    )
    assert collect_portal_sav_requests(db, requests_repository=box).collected == 2
    assert count_demandes(db) == 2
    assert all(row["collect_state"] == "collected" for row in box.rows.values())


# ---------------------------------------------------------------------------
# ⚠️ Échec au milieu — le comportement décidé au §3.3
# ---------------------------------------------------------------------------


def test_echec_du_marquage_apres_ecriture_principale_puis_relance(db):
    """Le processus meurt ENTRE l'écriture principale et le marquage portail.

    Comportement décidé et argumenté (module ``portal_intake``) : la ligne
    ``demandes_sav`` existe, la demande reste ``pending`` — donc elle sera
    RETENTÉE. Le passage suivant doit RETROUVER sa ligne (clé naturelle
    ``(serial, email, created_at)``) au lieu d'en créer une seconde, puis
    terminer le marquage.

    ⇒ jamais de perte silencieuse d'une demande client, jamais de doublon.
    """
    box = make_box()
    box.fail_marking_once = True

    first = collect_portal_sav_requests(db, requests_repository=box)
    assert first.collected == 0 and first.failed == 1
    # La ligne principale EST là (sa transaction avait été commitée)…
    assert count_demandes(db) == 1
    # …et la demande portail est restée en attente.
    assert box.rows[1]["collect_state"] == "pending"

    second = collect_portal_sav_requests(db, requests_repository=box)
    assert second.collected == 1
    # TOUJOURS une seule ligne : la relance a retrouvé la précédente.
    assert count_demandes(db) == 1
    assert box.rows[1]["collect_state"] == "collected"
    assert box.rows[1]["collected_demande_id"] == db.scalars(select(SavRequest)).one().id


def test_echec_de_l_ecriture_principale_laisse_la_demande_en_attente(db, monkeypatch):
    """Si l'écriture principale échoue, RIEN n'est marqué et RIEN n'est écrit."""
    box = make_box()

    def exploding_create(*_args, **_kwargs):
        raise RuntimeError("base principale indisponible")

    monkeypatch.setattr(
        "app.domain.repositories.sav.SavRepository.create_from_portal", exploding_create
    )
    summary = collect_portal_sav_requests(db, requests_repository=box)

    assert (summary.collected, summary.failed) == (0, 1)
    assert count_demandes(db) == 0, "aucune ligne partielle dans demandes_sav"
    assert box.rows[1]["collect_state"] == "pending", "la demande doit être retentée"


def test_une_demande_en_echec_n_empeche_pas_les_autres(db, monkeypatch):
    """Best-effort par demande : un lot ne s'arrête pas à la première panne."""
    box = make_box()
    box.deposit(
        PortalSavRequestDraft(
            public_key="eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee",
            organization_id=1,
            account_id=7,
            portal_asset_id="ffffffff-ffff-4fff-8fff-ffffffffffff",
            normalized_serial="MUZA-000191",
            contact_name="Jean Client",
            contact_email="jean@example.test",
            contact_phone=None,
            problem_description="Troisieme appareil, meme panne constatee.",
            submitted_at=datetime(2026, 7, 29, 11, 30, 0),
        )
    )
    original = FakeSavRequestRepository.collect_one

    def collect_one(self, request_id, *, persist_to_intranet):
        if request_id == 1:
            raise FakeSavRequestSequence("panne sur la premiere")
        return original(self, request_id, persist_to_intranet=persist_to_intranet)

    monkeypatch.setattr(FakeSavRequestRepository, "collect_one", collect_one)
    summary = collect_portal_sav_requests(db, requests_repository=box)

    assert (summary.collected, summary.failed) == (1, 1)
    assert count_demandes(db) == 1
    assert box.rows[1]["collect_state"] == "pending"
    assert box.rows[2]["collect_state"] == "collected"


def test_boite_illisible_etat_neutre(db, monkeypatch):
    """Base portail injoignable : état neutre, aucune exception qui remonte."""

    def exploding(*_args, **_kwargs):
        raise RuntimeError("portail injoignable")

    monkeypatch.setattr(FakeSavRequestRepository, "claim_next_pending", exploding)
    summary = collect_portal_sav_requests(db, requests_repository=FakeSavRequestRepository())
    assert (summary.collected, summary.skipped, summary.failed) == (0, 0, 0)
    assert count_demandes(db) == 0


def test_portail_non_configure_etat_neutre(db, monkeypatch):
    """``APSYS_PORTAL_DB_*`` absent = fonctionnalité désactivée, pas une erreur."""
    monkeypatch.setattr("app.application.rma.portal_intake.portal_engine", lambda: None)
    summary = collect_portal_sav_requests(db)  # aucun repository injecté
    assert (summary.collected, summary.skipped, summary.failed) == (0, 0, 0)
    assert count_demandes(db) == 0
    # Les lectures auxiliaires sont neutres elles aussi (écrans intranet intacts).
    assert portal_photo_counts([1, 2, 3]) == {}
    assert portal_photos_for_demande(1) == []
    assert portal_photo_content(1, 1) is None


# ---------------------------------------------------------------------------
# ⛔ D9 — LA PROMESSE CENTRALE
# ---------------------------------------------------------------------------


def test_aucun_rma_case_n_est_cree_a_aucun_moment_du_parcours(db):
    """⛔ D9, écrit comme un test explicite : DÉPÔT puis RELÈVE, et zéro dossier.

    C'est la promesse du lot. Le parcours complet — une demande déposée par un
    client, relevée par l'intranet, plusieurs fois de suite — ne crée AUCUN
    ``RmaCase`` et n'attribue AUCUN numéro ``RMA-AAAA-XXXXXX``. Un dossier
    n'apparaît qu'au clic d'un humain sur « Convertir » (test suivant).
    """
    box = make_box(photos=(PNG, JPEG))
    assert count_cases(db) == 0

    collect_portal_sav_requests(db, requests_repository=box)
    assert count_cases(db) == 0, "la relève ne crée JAMAIS de dossier (D9)"

    collect_portal_sav_requests(db, requests_repository=box)
    assert count_cases(db) == 0

    # Et aucune pièce jointe non plus : sans dossier, il n'y a rien à attacher.
    assert db.scalar(select(func.count()).select_from(RmaAttachment)) == 0
    # La demande existe bien, elle : la boîte est remplie, pas le dossier ouvert.
    assert count_demandes(db) == 1


def test_le_numero_rma_n_est_attribue_qu_a_la_conversion(db):
    """Contre-épreuve de D9 : le dossier et son numéro naissent AU CLIC."""
    from app.application.rma import convert_demande_to_case

    box = make_box()
    collect_portal_sav_requests(db, requests_repository=box)
    user = seed_user(db)
    client_row = seed_client(db)
    demande = db.scalars(select(SavRequest)).one()

    assert count_cases(db) == 0
    case = convert_demande_to_case(
        db, user, demande.id, client_id=client_row.id, client_name=client_row.nom
    )
    assert count_cases(db) == 1
    assert case.rma_number.startswith("RMA-")
    assert case.demande_sav_id == demande.id
    db.refresh(demande)
    assert demande.statut == "en_cours"


# ---------------------------------------------------------------------------
# Anti-double-conversion (reportée de S7)
# ---------------------------------------------------------------------------


def test_deux_conversions_de_la_meme_demande_donnent_un_seul_dossier(db):
    """Double-clic / double soumission ⇒ UN dossier, et un refus lisible.

    (La sérialisation sous concurrence RÉELLE — deux threads, verrou MariaDB —
    est prouvée par ``tests/test_portal_sav_intake_mariadb.py``.)
    """
    from app.application.rma import convert_demande_to_case
    from app.domain.rma.errors import DemandeAlreadyConvertedError

    box = make_box()
    collect_portal_sav_requests(db, requests_repository=box)
    user = seed_user(db)
    client_row = seed_client(db)
    demande = db.scalars(select(SavRequest)).one()

    first = convert_demande_to_case(
        db, user, demande.id, client_id=client_row.id, client_name=client_row.nom
    )
    with pytest.raises(DemandeAlreadyConvertedError) as raised:
        convert_demande_to_case(
            db, user, demande.id, client_id=client_row.id, client_name=client_row.nom
        )
    assert raised.value.rma_number == first.rma_number
    assert count_cases(db) == 1


# ---------------------------------------------------------------------------
# Photos : recopiées À LA CONVERSION, intactes et une seule fois
# ---------------------------------------------------------------------------


def test_photos_recopiees_intactes_a_la_conversion(db):
    """Les photos du client deviennent des pièces jointes du dossier, à l'octet.

    ⚠️ Écart déclaré : la recopie a lieu à la CONVERSION et non à la relève —
    avant le dossier, la base principale n'a aucune table capable de porter une
    pièce jointe de demande (cf. module ``portal_intake``).
    """
    from app.application.rma import convert_demande_to_case

    box = make_box(photos=(PNG, JPEG))
    collect_portal_sav_requests(db, requests_repository=box)
    user = seed_user(db)
    client_row = seed_client(db)
    demande = db.scalars(select(SavRequest)).one()

    # Avant conversion : rien dans la base principale, tout dans la boîte.
    assert db.scalar(select(func.count()).select_from(RmaAttachment)) == 0
    assert portal_photo_counts([demande.id], requests_repository=box) == {demande.id: 2}

    case = convert_demande_to_case(
        db, user, demande.id, client_id=client_row.id, client_name=client_row.nom
    )
    attached = transfer_portal_photos_to_case(
        db, user, case, demande.id, requests_repository=box
    )
    assert attached == 2

    rows = list(db.scalars(select(RmaAttachment).order_by(RmaAttachment.id)))
    assert [bytes(row.content) for row in rows] == [PNG, JPEG]
    assert [row.content_type for row in rows] == ["image/png", "image/jpeg"]
    assert all(row.kind == "photo" for row in rows)
    # Le client est l'auteur de ces photos : elles lui restent visibles.
    assert all(row.visibility == "customer" for row in rows)
    assert all(row.rma_case_id == case.id for row in rows)


def test_recopie_des_photos_idempotente(db):
    """Rejouer la recopie n'attache rien de plus (marquage ``transferred_at``)."""
    from app.application.rma import convert_demande_to_case

    box = make_box(photos=(PNG,))
    collect_portal_sav_requests(db, requests_repository=box)
    user = seed_user(db)
    client_row = seed_client(db)
    demande = db.scalars(select(SavRequest)).one()
    case = convert_demande_to_case(
        db, user, demande.id, client_id=client_row.id, client_name=client_row.nom
    )

    assert transfer_portal_photos_to_case(
        db, user, case, demande.id, requests_repository=box
    ) == 1
    assert transfer_portal_photos_to_case(
        db, user, case, demande.id, requests_repository=box
    ) == 0
    assert db.scalar(select(func.count()).select_from(RmaAttachment)) == 1


def test_recopie_ignore_une_demande_non_issue_du_portail(db):
    """Une demande créée autrement n'a pas de photos portail : aucune erreur."""
    from app.application.rma import convert_demande_to_case

    box = FakeSavRequestRepository()  # boîte VIDE
    user = seed_user(db)
    client_row = seed_client(db)
    from app.domain.repositories.sav import SavRepository

    demande = SavRepository(db).create_from_portal(
        serial=SERIAL,
        nom="Direct",
        email="direct@example.test",
        telephone=None,
        probleme="Demande saisie hors portail, pour verifier la robustesse.",
        created_at=SUBMITTED,
    )
    db.commit()
    case = convert_demande_to_case(
        db, user, demande.id, client_id=client_row.id, client_name=client_row.nom
    )
    assert transfer_portal_photos_to_case(
        db, user, case, demande.id, requests_repository=box
    ) == 0


def test_lecture_anti_idor_d_une_photo(db):
    """La photo doit appartenir à la demande de l'URL — sinon rien n'est servi."""
    box = make_box(photos=(PNG,))
    collect_portal_sav_requests(db, requests_repository=box)
    demande = db.scalars(select(SavRequest)).one()

    photo = portal_photo_content(demande.id, 1, requests_repository=box)
    assert photo is not None and photo.content == PNG
    # Un identifiant de photo inexistant, ou d'une AUTRE demande : rien.
    assert portal_photo_content(demande.id, 999, requests_repository=box) is None
    assert portal_photo_content(demande.id + 999, 1, requests_repository=box) is None


def test_aucune_demande_client_ne_part_au_miroir(db):
    """Non-régression : une demande client n'a AUCUNE raison d'être au miroir.

    Preuve STATIQUE (le miroir n'a pas de projection à exécuter ici) : ni la
    synchro miroir, ni les lecteurs publics, ni la liste des tables miroir
    requises ne connaissent les tables du canal SAV client. Rien à publier, donc
    rien qui puisse fuir vers la surface publique anonyme.
    """
    import pathlib

    from app.core.schema_validation import REQUIRED_MIRROR_TABLES

    root = pathlib.Path(__file__).resolve().parents[1] / "app"
    for relative in ("domain/mirror_sync.py", "domain/public_mirror.py"):
        source = (root / relative).read_text(encoding="utf-8")
        for forbidden in ("portal_sav_requests", "portal_sav_request_photos", "demandes_sav"):
            assert forbidden not in source, (
                f"{relative} référence {forbidden!r} : une demande client ne doit "
                "jamais être publiée au miroir."
            )
    assert not any("sav_request" in table for table in REQUIRED_MIRROR_TABLES)


def test_l_ancien_formulaire_public_anonyme_n_est_pas_rallume():
    """D9 : le canal d'entrée est ``/client/sav``, PAS un formulaire anonyme.

    L'application PUBLIQUE n'expose aucune route ``/sav`` : l'ancien formulaire
    public vit sur l'intranet et reste éteint par défaut
    (``APSYS_PUBLIC_SAV_ENABLED``) — ce lot n'y a pas touché.
    """
    from app.core.config import Settings
    from app.public_main import app as public_app

    paths = {getattr(route, "path", "") for route in public_app.routes}
    assert "/sav" not in paths
    assert not any(path.startswith("/sav/") for path in paths)
    # Le DÉFAUT du code reste FERMÉ pour l'ancien formulaire (la baseline de test
    # l'ouvre volontairement via l'environnement : on inspecte donc le champ, pas
    # une instance).
    assert Settings.model_fields["public_sav_enabled"].default is False


def test_photos_listees_sans_binaire_pour_l_ecran_de_decision(db):
    """L'écran de conversion liste les photos SANS charger les mégaoctets."""
    box = make_box(photos=(PNG, JPEG))
    collect_portal_sav_requests(db, requests_repository=box)
    demande = db.scalars(select(SavRequest)).one()

    photos = portal_photos_for_demande(demande.id, requests_repository=box)
    assert len(photos) == 2
    assert all(photo.content is None for photo in photos)
    assert all(photo.size_bytes > 0 for photo in photos)
