"""LOT H — les canaux qui échappaient à la règle d'intégrité (ANO-6, ANO-7, D-3).

Le lot 1.45.0 a posé dans ``ProductSaveService.persist`` la règle : changer le
**type produit** d'une série la RÉTROGRADE en amont d'``Expédié``, et est REFUSÉ au
statut ``Expédié`` ou en aval. *On peut retoucher un produit encore chez nous ; on
ne réécrit pas ce qu'un client a reçu.* Trois chemins ne passaient pas par elle :

1. **l'import CSV** (``ProductImportService``) écrit par ``upsert_admin`` /
   ``upsert_operator`` sans jamais appeler ``persist`` ;
2. **les bundles** : une série rétrogradée sortait du stock individuel mais restait
   dans son colis, et les routes d'expédition dépliaient le colis sans rien
   re-contrôler ;
3. **l'asymétrie non conforme** : le stock individuel exclut les non conformes
   depuis v2.29.1, ``stock_bundles`` non.

⚠️ **ÉCART DÉCLARÉ sur le trou nº 1** (détail en §« Écarts » de
``docs/ai/NOTE_LIVRAISON_LOT_H.md``). Le brief décrit l'import comme capable de
changer le produit d'une série existante, y compris expédiée. **C'est inexact sur
le code de `558accf`** : ``save_scan_item`` rejette TOUTE ligne visant une série
déjà affectée (« Produit deja affecte. », garde antérieure au lot 1.45.0, présente
depuis v1.19.5). L'import ne pouvait donc PAS réécrire l'identité d'une machine
livrée. Les tests ci-dessous le PROUVENT (``test_le_brief_etait_inexact_*``), puis
vérifient ce que le lot apporte réellement sur ce canal : le refus est désormais
MOTIVÉ par la règle métier elle-même (appelée, pas recopiée), et la
réinitialisation du contrôle qualité — seule divergence réellement atteignable
entre l'import et les deux autres canaux — est alignée.

⚠️ Les écritures produit passent par ``INSERT … ON DUPLICATE KEY UPDATE``
(dialecte MySQL) : ces tests tournent contre une **vraie MariaDB**
(testcontainers). Un vert SQLite ne prouverait rien. Auto-skip sans Docker.
"""

from __future__ import annotations

import importlib
import json
import re
import uuid

import pytest
from sqlalchemy import select

from app.domain.constants import (
    FINISHED_MANUFACTURING_STATUS,
    MANUFACTURING_SHEET_STATUS,
    NON_CONFORMING_STATUS,
    PUBLIC_MIRROR_STATUSES,
    QUALITY_IN_PROGRESS_STATUS,
    QUALITY_OK,
    QUALITY_PENDING,
    SHIPPED_LOCATION,
    SHIPPED_STATUS,
    STOCK_LOCATION,
    UNASSIGNED_PRODUCT,
    UNASSIGNED_STATUS,
)
from app.domain.models import Bundle, BundleItem, Product, ProductLog, QualityControl, User
from app.domain.product_save import (
    ProductSaveCommand,
    ProductSaveService,
    product_identity_changed,
    refuse_product_change_when_delivered,
)
from app.domain.repositories import (
    BundleRepository,
    CategoryRepository,
    ProductLogger,
    ProductRepository,
)
from app.domain.services import ProductImportService
from app.domain.shipping_eligibility import preparer_expedition

pytest_plugins = ["conftest_mariadb"]

ANCIEN_PRODUIT = "Tete T4"
NOUVEAU_PRODUIT = "Caisson Muza"


# ─────────────────────────────── Outillage commun ────────────────────────────


@pytest.fixture()
def user(mariadb_session):
    # Conteneur MariaDB partagé et chemins qui commitent : username unique.
    utilisateur = User(username=f"loth-{uuid.uuid4().hex[:8]}", password_hash="x", role="admin")
    mariadb_session.add(utilisateur)
    mariadb_session.commit()
    return utilisateur


def _serial() -> str:
    return f"LOTH-{uuid.uuid4().hex[:8].upper()}"


def _seed(
    session,
    *,
    serial: str,
    statut: str = FINISHED_MANUFACTURING_STATUS,
    emplacement: str | None = STOCK_LOCATION,
    produit: str = ANCIEN_PRODUIT,
    quality: str | None = QUALITY_OK,
) -> str:
    """Série affectée (par défaut : en stock, contrôle qualité OK, expédiable).

    ``client`` est renseigné parce que « Client » est un champ logistique système
    OBLIGATOIRE : sans lui, les tests d'expédition de bout en bout échoueraient sur
    la validation des champs, bien avant la garde d'éligibilité qu'ils visent.
    """
    session.add(
        Product(
            serial=serial,
            produit=produit,
            statut=statut,
            emplacement=emplacement,
            client="Client Nord",
            date_fab="2026-06-01",
            ordre_fabrication="OF-4242",
        )
    )
    if quality:
        session.add(
            QualityControl(
                serial=serial,
                resultat=quality,
                controle_visuel=quality,
                controle_fonctionnel=quality,
                controle_etiquette=quality,
                completed_steps=3,
                total_steps=3,
            )
        )
    session.commit()
    return serial


def _command(user, serial: str, **overrides) -> ProductSaveCommand:
    """Commande telle que les deux routes la construisent (cf. lot 1.45.0)."""
    params = {
        "serial": serial,
        "product_name": NOUVEAU_PRODUIT,
        "product_category_id": None,
        "product_family_id": None,
        "status_value": FINISHED_MANUFACTURING_STATUS,
        "emplacement_value": STOCK_LOCATION,
        "client_value": "",
        "date_fab_value": "2026-06-01",
        "ordre_fabrication_value": "OF-4242",
        "commentaire": "",
        "is_admin": True,
        "user": user,
        "custom_form_values": {},
    }
    params.update(overrides)
    return ProductSaveCommand(**params)


def _service(session) -> ProductImportService:
    """``ProductImportService`` en mode « administrateur des produits ».

    Aucun sous-ensemble n'est semé : ``resolve_category`` ne trouve rien et le nom
    de produit de la ligne est repris tel quel — c'est le comportement historique
    de l'import sur un libellé libre, et il suffit à tous les scénarios ici.
    """
    return ProductImportService(
        ProductRepository(session),
        CategoryRepository(session),
        ProductLogger(session),
        can_create_products=True,
    )


def _product(session, serial: str) -> Product | None:
    return session.scalar(select(Product).where(Product.serial == serial))


def _quality(session, serial: str) -> QualityControl | None:
    return session.scalar(select(QualityControl).where(QualityControl.serial == serial))


def _log(session, serial: str, action: str) -> ProductLog | None:
    return session.scalar(
        select(ProductLog)
        .where(ProductLog.serial == serial, ProductLog.action == action)
        .order_by(ProductLog.id.desc())
    )


def _bundle(session, user, serials: list[str], label: str = "Colis") -> str:
    """Crée un bundle et valide la transaction (libère le verrou du compteur)."""
    bundle = BundleRepository(session).create_bundle(serials, label, user)
    session.commit()
    return bundle.serial


def _stock_bundle(session, bundle_serial: str) -> dict | None:
    for ligne in BundleRepository(session).stock_bundles(500):
        if ligne["serial"] == bundle_serial:
            return ligne
    return None


# ═════════════════════ 1. ANO-6 — l'import CSV et la règle ════════════════════


@pytest.mark.parametrize("statut", PUBLIC_MIRROR_STATUSES)
def test_import_refuse_de_reecrire_l_identite_d_une_serie_livree(mariadb_session, user, statut):
    """Un test par statut de ``PUBLIC_MIRROR_STATUSES`` (les six) : ligne REJETÉE,
    motif de la règle métier remonté, série intacte."""
    serial = _seed(mariadb_session, serial=_serial(), statut=statut, emplacement=SHIPPED_LOCATION)

    resultat = _service(mariadb_session).save_scan_item(
        {"serial": serial, "produit": NOUVEAU_PRODUIT}, user, "created", "assigned"
    )

    assert resultat["status"] == "rejected"
    # Le motif est celui de la règle, pas un texte réécrit pour ce canal.
    assert statut in resultat["message"]
    assert "nouveau numero de serie" in resultat["message"].lower()
    assert NOUVEAU_PRODUIT in resultat["message"]
    # Rien n'a bougé : ni le produit, ni le statut, ni le contrôle qualité.
    produit = _product(mariadb_session, serial)
    assert produit.produit == ANCIEN_PRODUIT
    assert produit.statut == statut
    assert _quality(mariadb_session, serial).resultat == QUALITY_OK


def test_une_ligne_refusee_ne_fait_pas_echouer_l_import(mariadb_session, user):
    """D-2 : la ligne refusée est rejetée AVEC son motif, et l'import CONTINUE.

    Un import de 500 lignes ne doit pas échouer en entier pour une machine livrée.
    """
    livree = _seed(
        mariadb_session, serial=_serial(), statut=SHIPPED_STATUS, emplacement=SHIPPED_LOCATION
    )
    avant, apres = _serial(), _serial()

    resume = _service(mariadb_session).import_items(
        [
            {"serial": avant, "produit": NOUVEAU_PRODUIT},
            {"serial": livree, "produit": NOUVEAU_PRODUIT},
            {"serial": apres, "produit": NOUVEAU_PRODUIT},
        ],
        user,
        "created",
        "assigned",
    )

    assert (resume["total"], resume["saved"], resume["rejected"]) == (3, 2, 1)
    rejets = [ligne for ligne in resume["results"] if ligne["status"] == "rejected"]
    assert [ligne["serial"] for ligne in rejets] == [livree]
    assert SHIPPED_STATUS in rejets[0]["message"]
    # Les lignes qui ENCADRENT la ligne refusée sont bien passées — la rejetée ne
    # coupe pas l'import en deux.
    assert _product(mariadb_session, avant).produit == NOUVEAU_PRODUIT
    assert _product(mariadb_session, apres).produit == NOUVEAU_PRODUIT
    assert _product(mariadb_session, livree).produit == ANCIEN_PRODUIT
    assert _product(mariadb_session, livree).statut == SHIPPED_STATUS


@pytest.mark.parametrize(
    "statut",
    [
        QUALITY_IN_PROGRESS_STATUS,
        MANUFACTURING_SHEET_STATUS,
        FINISHED_MANUFACTURING_STATUS,
        NON_CONFORMING_STATUS,
    ],
)
def test_le_brief_etait_inexact_l_import_ne_peut_pas_non_plus_retrograder(
    mariadb_session, user, statut
):
    """ÉCART DÉCLARÉ. Le brief attendait ici « QC effacé + statut/emplacement
    rétrogradés, comme sur le canal web ». Ce cas est INATTEIGNABLE sur l'import :
    la ligne est rejetée par la garde « Produit deja affecte. » (antérieure au lot
    1.45.0). Ce test verrouille ce qui se passe RÉELLEMENT — rejet et AUCUNE
    écriture — pour que la prochaine personne ne cherche pas une rétrogradation
    qui n'a jamais eu lieu."""
    serial = _seed(mariadb_session, serial=_serial(), statut=statut)

    resultat = _service(mariadb_session).save_scan_item(
        {"serial": serial, "produit": NOUVEAU_PRODUIT}, user, "created", "assigned"
    )

    assert resultat["status"] == "rejected"
    assert resultat["message"] == "Produit deja affecte."
    produit = _product(mariadb_session, serial)
    assert (produit.produit, produit.statut, produit.emplacement) == (
        ANCIEN_PRODUIT,
        statut,
        STOCK_LOCATION,
    )
    assert _quality(mariadb_session, serial).resultat == QUALITY_OK


def test_le_brief_etait_inexact_meme_une_serie_expediee_etait_deja_protegee(
    mariadb_session, user
):
    """La preuve du diagnostic corrigé : la protection ne vient PAS de ce lot.

    On appelle la garde historique telle qu'elle existe dans le code de départ —
    « une série déjà affectée est rejetée » — indépendamment du statut. Le lot H
    n'ouvre donc aucune porte et n'en referme aucune sur ce point : il MOTIVE le
    refus et branche la règle. Le jeu des lignes acceptées est inchangé.
    """
    service = _service(mariadb_session)
    for statut in (SHIPPED_STATUS, FINISHED_MANUFACTURING_STATUS, QUALITY_IN_PROGRESS_STATUS):
        serial = _seed(mariadb_session, serial=_serial(), statut=statut)
        resultat = service.save_scan_item(
            {"serial": serial, "produit": NOUVEAU_PRODUIT}, user, "created", "assigned"
        )
        assert resultat["status"] == "rejected", statut
        assert _product(mariadb_session, serial).produit == ANCIEN_PRODUIT, statut


def test_la_regle_est_appelee_par_l_import_pas_recopiee(mariadb_session, user):
    """Réutilisation sans duplication : le message rendu par l'import est EXACTEMENT
    celui produit par la fonction unique de ``app/domain/product_save.py``."""
    serial = _seed(
        mariadb_session, serial=_serial(), statut=SHIPPED_STATUS, emplacement=SHIPPED_LOCATION
    )

    resultat = _service(mariadb_session).save_scan_item(
        {"serial": serial, "produit": NOUVEAU_PRODUIT}, user, "created", "assigned"
    )

    attendu = None
    try:
        refuse_product_change_when_delivered(
            serial=serial, product_name=NOUVEAU_PRODUIT, statut=SHIPPED_STATUS
        )
    except Exception as exc:  # noqa: BLE001 — c'est le message qu'on compare
        attendu = str(exc)
    assert attendu is not None
    assert resultat["message"] == attendu


def test_le_predicat_d_identite_est_le_meme_pour_tous_les_canaux():
    """La frontière « on affecte » / « on réécrit » est écrite UNE fois."""
    assert product_identity_changed(ANCIEN_PRODUIT, NOUVEAU_PRODUIT) is True
    assert product_identity_changed(ANCIEN_PRODUIT, ANCIEN_PRODUIT) is False
    # Première affectation : ce n'est pas un remplacement.
    assert product_identity_changed(UNASSIGNED_PRODUCT, NOUVEAU_PRODUIT) is False
    assert product_identity_changed(None, NOUVEAU_PRODUIT) is False


# ─────────────── ANO-6 : réinitialisation QC alignée sur ``persist`` ──────────


def test_affectation_par_import_reinitialise_le_controle_qualite(mariadb_session, user):
    """D-2 : la seule divergence ATTEIGNABLE entre l'import et ``persist``.

    Une série non affectée portant un contrôle qualité résiduel reçoit un produit
    par import ⇒ son contrôle repart de zéro, comme sur les canaux web et mobile.
    """
    serial = _seed(
        mariadb_session,
        serial=_serial(),
        statut=UNASSIGNED_STATUS,
        emplacement=None,
        produit=UNASSIGNED_PRODUCT,
        quality=QUALITY_OK,
    )

    resultat = _service(mariadb_session).save_scan_item(
        {"serial": serial, "produit": NOUVEAU_PRODUIT}, user, "created", "assigned"
    )

    assert resultat["status"] == "saved", resultat
    assert _product(mariadb_session, serial).produit == NOUVEAU_PRODUIT
    assert _quality(mariadb_session, serial).resultat == QUALITY_PENDING


def test_import_d_une_serie_neuve_ne_cree_aucun_controle_qualite(mariadb_session, user):
    """Non-régression du chemin de masse : condition IDENTIQUE à ``persist``, qui ne
    réinitialise que si la série EXISTAIT. Une création n'a rien à réinitialiser —
    et l'import ne doit pas se mettre à semer des lignes de contrôle."""
    serial = _serial()

    resultat = _service(mariadb_session).save_scan_item(
        {"serial": serial, "produit": NOUVEAU_PRODUIT}, user, "created", "assigned"
    )

    assert resultat["status"] == "saved", resultat
    assert _quality(mariadb_session, serial) is None


# ───────────────── ANO-6 : PAS DE FAUX POSITIF (chemin de masse) ─────────────


def test_un_import_qui_ne_change_pas_le_type_produit_ne_retrograde_rien(mariadb_session, user):
    """LA régression la plus probable de ce lot (l'import est un chemin de masse).

    Un import mêlant des séries neuves et des séries non affectées passe en entier ;
    et une série EN STOCK, absente de l'import, reste expédiable — par le stock
    individuel comme par son bundle.
    """
    products = ProductRepository(mariadb_session)
    # Témoin : en stock, dans un bundle, hors de l'import.
    temoin = _seed(mariadb_session, serial=_serial())
    bundle_serial = _bundle(mariadb_session, user, [temoin], "Colis temoin")
    assert products.count_stock(search=temoin) == 0  # regroupé ⇒ hors stock individuel (v1.41.0)
    assert _stock_bundle(mariadb_session, bundle_serial)["count"] == 1

    non_affectees = [
        _seed(
            mariadb_session,
            serial=_serial(),
            statut=UNASSIGNED_STATUS,
            emplacement=None,
            produit=UNASSIGNED_PRODUCT,
            quality=None,
        )
        for _ in range(2)
    ]
    neuves = [_serial() for _ in range(3)]

    resume = _service(mariadb_session).import_items(
        [{"serial": serial, "produit": NOUVEAU_PRODUIT} for serial in neuves + non_affectees],
        user,
        "created",
        "assigned",
    )

    # Aucun rejet, aucun refus : cinq lignes, cinq enregistrements.
    assert (resume["total"], resume["saved"], resume["rejected"]) == (5, 5, 0)
    assert all(ligne["status"] == "saved" for ligne in resume["results"]), resume["results"]
    # Le témoin n'a pas bougé d'un pouce, et son colis est intact.
    produit = _product(mariadb_session, temoin)
    assert (produit.produit, produit.statut, produit.emplacement) == (
        ANCIEN_PRODUIT,
        FINISHED_MANUFACTURING_STATUS,
        STOCK_LOCATION,
    )
    assert _quality(mariadb_session, temoin).resultat == QUALITY_OK
    assert BundleRepository(mariadb_session).product_serials(bundle_serial) == [temoin]
    assert _stock_bundle(mariadb_session, bundle_serial)["count"] == 1
    # Aucune rétrogradation nulle part.
    assert _log(mariadb_session, temoin, "produit_change_retrograde") is None
    for serial in neuves + non_affectees:
        assert _log(mariadb_session, serial, "produit_change_retrograde") is None


def test_reimporter_la_meme_ligne_garde_le_refus_historique(mariadb_session, user):
    """Faux positif à écarter côté MOTIF : une ligne qui vise une série déjà
    affectée SANS changer son type produit doit garder le message historique — le
    refus d'intégrité ne doit pas se mettre à parler de machines livrées."""
    service = _service(mariadb_session)
    en_stock = _seed(mariadb_session, serial=_serial())
    livree = _seed(
        mariadb_session, serial=_serial(), statut=SHIPPED_STATUS, emplacement=SHIPPED_LOCATION
    )

    for serial in (en_stock, livree):
        resultat = service.save_scan_item(
            {"serial": serial, "produit": ANCIEN_PRODUIT}, user, "created", "assigned"
        )
        assert resultat["status"] == "rejected", serial
        assert resultat["message"] == "Produit deja affecte.", serial


def test_une_ligne_en_corbeille_garde_sa_priorite_de_refus(mariadb_session, user):
    """L'ordre des gardes est inchangé : la corbeille se prononce AVANT l'intégrité
    (sinon une série supprimée expédiée renverrait le mauvais message)."""
    serial = _seed(
        mariadb_session, serial=_serial(), statut=SHIPPED_STATUS, emplacement=SHIPPED_LOCATION
    )
    produit = _product(mariadb_session, serial)
    from app.domain.models import utc_now

    produit.deleted_at = utc_now()
    mariadb_session.commit()

    resultat = _service(mariadb_session).save_scan_item(
        {"serial": serial, "produit": NOUVEAU_PRODUIT}, user, "created", "assigned"
    )

    assert resultat["status"] == "rejected"
    assert "corbeille" in resultat["message"].lower()


# ═══════════════════ 2. ANO-7 — la série sort de son bundle ═══════════════════


def test_une_serie_qui_change_d_identite_sort_de_son_bundle_qui_survit(mariadb_session, user):
    """D-1 : on sort l'élément, on NE supprime PAS le bundle, on journalise."""
    serial = _seed(mariadb_session, serial=_serial())
    bundle_serial = _bundle(mariadb_session, user, [serial], "Colis d'une piece")
    repo = BundleRepository(mariadb_session)
    assert _stock_bundle(mariadb_session, bundle_serial)["count"] == 1

    ProductSaveService(mariadb_session).persist(_command(user, serial))

    # La série a quitté le colis…
    assert repo.product_serials(bundle_serial) == []
    # …mais le colis EXISTE toujours, avec son numéro et son étiquette.
    survivant = repo.find_by_serial(bundle_serial)
    assert survivant is not None
    assert survivant["label"] == "Colis d'une piece"
    assert survivant["item_count"] == 0
    assert mariadb_session.scalar(select(Bundle).where(Bundle.serial == bundle_serial)) is not None
    # Devenu vide, il n'est plus proposé à l'expédition.
    assert _stock_bundle(mariadb_session, bundle_serial) is None


def test_la_sortie_du_bundle_est_journalisee_des_deux_cotes(mariadb_session, user):
    """« Pourquoi ce colis annoncé à quatre pièces n'en contient plus que trois ? »
    — la réponse doit être trouvable depuis le COLIS, pas seulement depuis la série
    dont on ne connaît justement plus l'identité."""
    serial = _seed(mariadb_session, serial=_serial())
    bundle_serial = _bundle(mariadb_session, user, [serial], "Colis journalise")

    ProductSaveService(mariadb_session).persist(_command(user, serial))

    # Côté colis : une entrée dédiée, portée par le numéro de bundle.
    trace = _log(mariadb_session, bundle_serial, "bundle_item_retire")
    assert trace is not None
    assert json.loads(trace.ancienne_valeur)["serie"] == serial
    assert json.loads(trace.ancienne_valeur)["produit"] == ANCIEN_PRODUIT
    apres = json.loads(trace.nouvelle_valeur)
    assert apres["produit"] == NOUVEAU_PRODUIT
    assert "sortie du bundle" in apres["motif"].lower()
    assert "conserve" in apres["motif"].lower()
    # Côté série : le numéro du colis quitté figure dans la trace de rétrogradation.
    retro = _log(mariadb_session, serial, "produit_change_retrograde")
    assert json.loads(retro.ancienne_valeur)["bundles"] == [bundle_serial]


def test_un_refus_ne_retire_rien_du_bundle(mariadb_session, user):
    """Corollaire : une série livrée refuse le changement, donc reste dans son colis
    (le retrait est décidé APRÈS le refus, jamais avant)."""
    from app.domain.product_save import ProductChangeRefusedError

    serial = _seed(
        mariadb_session, serial=_serial(), statut=SHIPPED_STATUS, emplacement=SHIPPED_LOCATION
    )
    bundle_serial = _bundle(mariadb_session, user, [serial], "Colis parti")

    with pytest.raises(ProductChangeRefusedError):
        ProductSaveService(mariadb_session).persist(_command(user, serial))

    assert BundleRepository(mariadb_session).product_serials(bundle_serial) == [serial]


def test_scenario_complet_le_colis_de_trois_n_en_expedie_plus_que_deux(mariadb_session, user):
    """LE scénario du brief : bundle de trois, on change l'identité de l'une ⇒ le
    colis n'expédie plus que les deux autres, et la troisième n'est expédiable par
    AUCUN chemin."""
    a, b, c = (_seed(mariadb_session, serial=_serial()) for _ in range(3))
    bundle_serial = _bundle(mariadb_session, user, [a, b, c], "Colis de trois")
    repo = BundleRepository(mariadb_session)
    products = ProductRepository(mariadb_session)
    assert _stock_bundle(mariadb_session, bundle_serial)["count"] == 3

    ProductSaveService(mariadb_session).persist(_command(user, c))

    # Le colis n'annonce plus que deux pièces, et ne déplie que celles-là.
    assert _stock_bundle(mariadb_session, bundle_serial)["count"] == 2
    assert sorted(repo.product_serials(bundle_serial)) == sorted([a, b])
    preparation = preparer_expedition(mariadb_session, [], [bundle_serial])
    assert preparation.ok
    assert sorted(preparation.all_serials) == sorted([a, b])

    # …et c n'est expédiable par AUCUN chemin :
    assert products.count_stock(search=c) == 0  # ni par le stock individuel
    assert products.stock_list(search=c) == []
    assert c not in repo.product_serials(bundle_serial)  # ni par son ancien colis
    assert c not in preparation.all_serials
    # ni par un POST direct sur l'une ou l'autre des routes d'expédition : la garde
    # d'éligibilité (D-4) le refuse, qu'il soit présenté seul ou dans un bundle.
    direct = preparer_expedition(mariadb_session, [c], [])
    assert not direct.ok
    assert direct.all_serials == []
    assert direct.blocked[0][0] == c


# ═════════════ 3. Troisième trou — l'asymétrie « non conforme » (D-3) ═════════


def test_un_bundle_contenant_un_non_conforme_disparait_en_entier_de_la_liste(
    mariadb_session, user
):
    """D-3, choix retenu et ARGUMENTÉ dans la note : c'est le BUNDLE ENTIER qui
    disparaît, pas seulement l'élément. Un bundle est un COLIS : le produit non
    conforme est physiquement dedans."""
    sain_1 = _seed(mariadb_session, serial=_serial())
    sain_2 = _seed(mariadb_session, serial=_serial())
    mauvais = _seed(mariadb_session, serial=_serial(), statut=NON_CONFORMING_STATUS)
    bundle_serial = _bundle(mariadb_session, user, [sain_1, sain_2, mauvais], "Colis douteux")

    assert _stock_bundle(mariadb_session, bundle_serial) is None
    # Le bundle n'est pas supprimé pour autant : il reste consultable et corrigeable.
    assert BundleRepository(mariadb_session).find_by_serial(bundle_serial)["item_count"] == 3


def test_le_bundle_redevient_expediable_quand_le_non_conforme_est_regularise(
    mariadb_session, user
):
    """L'exclusion est un ÉTAT, pas une condamnation : elle suit le statut."""
    sain = _seed(mariadb_session, serial=_serial())
    mauvais = _seed(mariadb_session, serial=_serial(), statut=NON_CONFORMING_STATUS)
    bundle_serial = _bundle(mariadb_session, user, [sain, mauvais], "Colis a regulariser")
    assert _stock_bundle(mariadb_session, bundle_serial) is None

    _product(mariadb_session, mauvais).statut = FINISHED_MANUFACTURING_STATUS
    mariadb_session.commit()

    assert _stock_bundle(mariadb_session, bundle_serial)["count"] == 2


def test_l_expedition_d_un_bundle_contenant_un_non_conforme_est_refusee(mariadb_session, user):
    """D-3 sur le SECOND chemin (expédition, pas seulement la liste) : même verdict.

    C'est la contrepartie indispensable du choix « le bundle entier disparaît » :
    disparaître d'une liste est silencieux, le refus explique.
    """
    sain = _seed(mariadb_session, serial=_serial())
    mauvais = _seed(mariadb_session, serial=_serial(), statut=NON_CONFORMING_STATUS)
    bundle_serial = _bundle(mariadb_session, user, [sain, mauvais], "Colis refuse")

    preparation = preparer_expedition(mariadb_session, [], [bundle_serial])

    assert not preparation.ok
    assert preparation.all_serials == []  # on n'expédie RIEN du colis, pas même le sain
    assert (mauvais, "produit non conforme", bundle_serial) in preparation.blocked
    assert mauvais in preparation.message()
    assert "non conforme" in preparation.message()


def test_non_regression_le_stock_individuel_se_comporte_exactement_comme_avant(
    mariadb_session, user
):
    """v2.29.1 et v1.41.0 restent vrais, mot pour mot."""
    products = ProductRepository(mariadb_session)
    libre = _seed(mariadb_session, serial=_serial())
    non_conforme = _seed(mariadb_session, serial=_serial(), statut=NON_CONFORMING_STATUS)
    hors_stock = _seed(mariadb_session, serial=_serial(), emplacement=None)
    regroupe = _seed(mariadb_session, serial=_serial())
    _bundle(mariadb_session, user, [regroupe], "Colis non regression")

    assert products.count_stock(search=libre) == 1  # le cas normal
    assert products.count_stock(search=non_conforme) == 0  # v2.29.1
    assert products.count_stock(search=hors_stock) == 0  # emplacement != Stock
    assert products.count_stock(search=regroupe) == 0  # v1.41.0
    assert [row["serial"] for row in products.stock_list(search=libre)] == [libre]


# ══════════════ 4. D-4 — défense en profondeur sur l'expédition ══════════════


@pytest.mark.parametrize(
    ("statut", "emplacement", "motif"),
    [
        (NON_CONFORMING_STATUS, STOCK_LOCATION, "produit non conforme"),
        (QUALITY_IN_PROGRESS_STATUS, None, "produit hors stock"),
        (FINISHED_MANUFACTURING_STATUS, None, "produit hors stock"),
        (MANUFACTURING_SHEET_STATUS, STOCK_LOCATION, None),
    ],
)
def test_la_garde_reprend_le_critere_du_stock_individuel(
    mariadb_session, user, statut, emplacement, motif
):
    """Le critère est celui du stock individuel moins « non regroupé » : actif,
    emplacement « Stock », statut ≠ « Non conforme ». Dernière ligne du tableau :
    un statut inattendu MAIS en stock passe — la garde ne réinvente pas une liste
    blanche de statuts, elle applique le critère existant."""
    serial = _seed(mariadb_session, serial=_serial(), statut=statut, emplacement=emplacement)
    bundle_serial = _bundle(mariadb_session, user, [serial], "Colis critere")

    preparation = preparer_expedition(mariadb_session, [], [bundle_serial])

    if motif is None:
        assert preparation.ok
        assert preparation.all_serials == [serial]
    else:
        assert not preparation.ok
        assert motif in preparation.blocked[0][1]


def test_un_produit_deja_expedie_est_ecarte_sans_bruit(mariadb_session, user):
    """Un bundle partiellement expédié reste expédiable pour le RESTE : le produit
    déjà parti est écarté, pas bloqué (c'est ce que la docstring des routes
    annonçait déjà, sans que le code ne le fasse)."""
    parti = _seed(
        mariadb_session, serial=_serial(), statut=SHIPPED_STATUS, emplacement=SHIPPED_LOCATION
    )
    reste = _seed(mariadb_session, serial=_serial())
    bundle_serial = _bundle(mariadb_session, user, [parti, reste], "Colis partiel")

    preparation = preparer_expedition(mariadb_session, [], [bundle_serial])

    assert preparation.ok
    assert preparation.all_serials == [reste]
    assert preparation.already_shipped == [parti]


def test_un_produit_introuvable_ou_en_corbeille_bloque_le_lot(mariadb_session, user):
    """Les deux cas qu'aucune liste ne peut rattraper : le lien du bundle pointe sur
    une série absente, ou sur une série mise en corbeille après l'assemblage."""
    from app.domain.models import utc_now

    fantome = _serial()
    corbeille = _seed(mariadb_session, serial=_serial())
    bundle_serial = _bundle(mariadb_session, user, [fantome, corbeille], "Colis abime")
    _product(mariadb_session, corbeille).deleted_at = utc_now()
    mariadb_session.commit()

    preparation = preparer_expedition(mariadb_session, [], [bundle_serial])

    assert not preparation.ok
    motifs = {serial: motif for serial, motif, _ in preparation.blocked}
    assert motifs[fantome] == "produit introuvable"
    assert motifs[corbeille] == "produit en corbeille"


def test_la_garde_couvre_aussi_les_produits_libres(mariadb_session, user):
    """ÉCART DÉCLARÉ (extension au-delà de D-4, qui ne mandate que les produits
    dépliés d'un bundle) : la garde couvre AUSSI les numéros libres postés
    directement. Sans cela, « la série rétrogradée n'est expédiable par aucun
    chemin » serait faux au niveau HTTP — un POST ``serial[]`` suffisait."""
    non_conforme = _seed(mariadb_session, serial=_serial(), statut=NON_CONFORMING_STATUS)
    sain = _seed(mariadb_session, serial=_serial())

    assert preparer_expedition(mariadb_session, [sain], []).ok
    refus = preparer_expedition(mariadb_session, [sain, non_conforme], [])
    assert not refus.ok
    assert refus.all_serials == []


# ─────────── D-4 sur les DEUX canaux réels (web ET /api/mobile/...) ───────────


@pytest.fixture()
def mariadb_client(test_env, mariadb_engine, monkeypatch):
    """TestClient branché sur MariaDB (même motif que test_product_change_integrity)."""
    from sqlalchemy.orm import sessionmaker
    from starlette.testclient import TestClient

    from app.core.database import get_db
    from app.core.login_rate_guard import LoginRateGuard

    api_auth = importlib.import_module("app.api.routes.auth")
    monkeypatch.setattr(
        api_auth, "_login_guard", LoginRateGuard(ip_max=1000, user_max=1000, window_seconds=300)
    )
    factory = sessionmaker(bind=mariadb_engine, autoflush=False, expire_on_commit=False)
    main = importlib.import_module("app.main")

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    client = TestClient(main.app, client=("127.0.0.1", 50000))
    try:
        yield client, factory
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        client.close()


def _seed_compte(factory) -> tuple[str, str]:
    from app.core.security import hash_password

    username, password = f"loth-{uuid.uuid4().hex[:8]}", "Sup3r-Secret-Pwd!"
    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role="superadmin"))
        db.commit()
    finally:
        db.close()
    return username, password


def _seed_colis_douteux(factory) -> tuple[str, str, str]:
    """Un bundle de deux produits en stock dont UN est non conforme."""
    db = factory()
    try:
        utilisateur = User(username=f"loth-{uuid.uuid4().hex[:8]}", password_hash="x", role="admin")
        db.add(utilisateur)
        db.commit()
        sain = _seed(db, serial=_serial())
        mauvais = _seed(db, serial=_serial(), statut=NON_CONFORMING_STATUS)
        bundle_serial = _bundle(db, utilisateur, [sain, mauvais], "Colis deux canaux")
        return bundle_serial, sain, mauvais
    finally:
        db.close()


def _statuts(factory, serials: list[str]) -> list[str]:
    db = factory()
    try:
        return [_product(db, serial).statut for serial in serials]
    finally:
        db.close()


def test_canal_mobile_refuse_le_bundle_non_eligible(mariadb_client):
    """``/api/mobile/ship`` : refus dans le format d'erreur EXISTANT de la route
    (HTTP 200 + ``status=error``) — aucun format nouveau, APK 1.2.1 intacte."""
    client, factory = mariadb_client
    username, password = _seed_compte(factory)
    login = client.post("/api/mobile/login", json={"username": username, "password": password})
    assert login.status_code == 200, login.text
    csrf = login.json()["csrf_token"]
    bundle_serial, sain, mauvais = _seed_colis_douteux(factory)

    reponse = client.post(
        "/api/mobile/ship",
        json={
            "csrf_token": csrf,
            "bundle_serials": [bundle_serial],
            "order_number": "CMD-LOTH-1",
        },
    )

    assert reponse.status_code == 200  # piège contractuel volontaire, préservé
    corps = reponse.json()
    assert corps["status"] == "error"
    assert mauvais in corps["message"]
    assert "non conforme" in corps["message"]
    # RIEN n'est parti — pas même le produit sain du colis.
    assert _statuts(factory, [sain, mauvais]) == [
        FINISHED_MANUFACTURING_STATUS,
        NON_CONFORMING_STATUS,
    ]


@pytest.mark.slow
def test_canal_web_refuse_le_bundle_non_eligible_avec_le_meme_verdict(mariadb_client):
    """``/logistique/delivery-note/create`` : MÊME verdict, MÊME message, traduit en
    message sur la redirection. C'est le point de D-4 : un seul critère, deux
    canaux."""
    client, factory = mariadb_client
    username, password = _seed_compte(factory)
    accueil = client.get("/")
    csrf = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', accueil.text).group(1)
    login = client.post(
        "/login",
        data={"username": username, "password": password, "csrf_token": csrf},
        follow_redirects=False,
    )
    assert login.status_code == 303, login.text
    csrf = re.search(
        r'name="csrf_token"[^>]*value="([^"]+)"', client.get("/logistique").text
    ).group(1)
    bundle_serial, sain, mauvais = _seed_colis_douteux(factory)

    reponse = client.post(
        "/logistique/delivery-note/create",
        data={
            "csrf_token": csrf,
            "bundle_serial[]": bundle_serial,
            "order_number": "CMD-LOTH-2",
        },
        follow_redirects=False,
    )

    assert reponse.status_code == 303
    message = reponse.headers["location"]
    assert "refus" in message.lower()
    assert mauvais in message
    assert _statuts(factory, [sain, mauvais]) == [
        FINISHED_MANUFACTURING_STATUS,
        NON_CONFORMING_STATUS,
    ]


@pytest.mark.slow
def test_la_route_d_expedition_simple_orpheline_est_gardee_aussi(mariadb_client):
    """``POST /logistique/ship`` : troisième route, sans formulaire dans aucun
    gabarit depuis v2.52.0 mais TOUJOURS MONTÉE — donc atteignable par POST. C'est
    littéralement « le chemin qu'on n'avait pas vu » : elle porte la même garde."""
    client, factory = mariadb_client
    username, password = _seed_compte(factory)
    accueil = client.get("/")
    csrf = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', accueil.text).group(1)
    assert (
        client.post(
            "/login",
            data={"username": username, "password": password, "csrf_token": csrf},
            follow_redirects=False,
        ).status_code
        == 303
    )
    csrf = re.search(
        r'name="csrf_token"[^>]*value="([^"]+)"', client.get("/logistique").text
    ).group(1)
    db = factory()
    try:
        non_conforme = _seed(db, serial=_serial(), statut=NON_CONFORMING_STATUS)
        sain = _seed(db, serial=_serial())
    finally:
        db.close()

    reponse = client.post(
        "/logistique/ship",
        data={
            "csrf_token": csrf,
            "serial[]": [non_conforme, sain],
            "order_number": "CMD-LOTH-5",
        },
        follow_redirects=False,
    )

    assert reponse.status_code == 303
    assert "refus" in reponse.headers["location"].lower()
    assert non_conforme in reponse.headers["location"]
    # Aucun des deux n'est parti : le refus porte sur le LOT.
    assert _statuts(factory, [non_conforme, sain]) == [
        NON_CONFORMING_STATUS,
        FINISHED_MANUFACTURING_STATUS,
    ]


def _seed_colis_sain(factory, label: str) -> tuple[str, list[str]]:
    """Un bundle de deux produits en stock, prêts à partir."""
    db = factory()
    try:
        utilisateur = User(username=f"loth-{uuid.uuid4().hex[:8]}", password_hash="x", role="admin")
        db.add(utilisateur)
        db.commit()
        serials = [_seed(db, serial=_serial()) for _ in range(2)]
        return _bundle(db, utilisateur, serials, label), serials
    finally:
        db.close()


def test_canal_mobile_expedie_toujours_un_bundle_sain(mariadb_client):
    """Non-régression de l'expédition mobile : la garde ne bloque QUE ce qu'elle doit."""
    client, factory = mariadb_client
    username, password = _seed_compte(factory)
    login = client.post("/api/mobile/login", json={"username": username, "password": password})
    assert login.status_code == 200, login.text
    bundle_serial, serials = _seed_colis_sain(factory, "Colis mobile sain")

    reponse = client.post(
        "/api/mobile/ship",
        json={
            "csrf_token": login.json()["csrf_token"],
            "bundle_serials": [bundle_serial],
            "order_number": "CMD-LOTH-3",
        },
    )

    assert reponse.status_code == 200, reponse.text
    corps = reponse.json()
    assert corps["status"] == "ok", corps
    assert corps["shipped"] == 2
    assert corps["bundles"] == [bundle_serial]
    assert _statuts(factory, serials) == [SHIPPED_STATUS, SHIPPED_STATUS]


@pytest.mark.slow
def test_canal_web_expedie_toujours_un_bundle_sain(mariadb_client):
    """Non-régression de l'expédition web : packing list créée, produits expédiés."""
    client, factory = mariadb_client
    username, password = _seed_compte(factory)
    accueil = client.get("/")
    csrf = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', accueil.text).group(1)
    assert (
        client.post(
            "/login",
            data={"username": username, "password": password, "csrf_token": csrf},
            follow_redirects=False,
        ).status_code
        == 303
    )
    csrf = re.search(
        r'name="csrf_token"[^>]*value="([^"]+)"', client.get("/logistique").text
    ).group(1)
    bundle_serial, serials = _seed_colis_sain(factory, "Colis web sain")

    reponse = client.post(
        "/logistique/delivery-note/create",
        data={"csrf_token": csrf, "bundle_serial[]": bundle_serial, "order_number": "CMD-LOTH-4"},
        follow_redirects=False,
    )

    assert reponse.status_code == 303
    assert "creee" in reponse.headers["location"].lower(), reponse.headers["location"]
    assert _statuts(factory, serials) == [SHIPPED_STATUS, SHIPPED_STATUS]


# ═════════ 5. §5/§7 — les requêtes de DIAGNOSTIC du parc existant ════════════
#
# Ce lot empêche les NOUVEAUX cas ; il ne répare pas les anciens (décision PO
# explicite : ce serait une opération de données, pas un lot de code). Le PO a
# besoin de savoir COMBIEN. Les deux requêtes ci-dessous sont celles reproduites
# dans ``docs/ai/NOTE_LIVRAISON_LOT_H.md``, MOT POUR MOT : elles sont testées ici
# pour qu'on ne livre pas une requête approximative sur une base de production.
# Elles ne LISENT que — aucun UPDATE, aucun DELETE.

DIAGNOSTIC_SERIES_SANS_QC_OK = """
SELECT COUNT(*) AS series_incoherentes
FROM Serial_Number p
LEFT JOIN controles_qualite q ON q.serial = p.serial
WHERE p.deleted_at IS NULL
  AND p.produit <> 'Numéro de série non affecté'
  AND (p.statut = 'Produit fabriqué' OR p.emplacement = 'Stock')
  AND (q.id IS NULL OR q.resultat <> 'ok')
"""

DIAGNOSTIC_BUNDLES_AVEC_NON_CONFORME = """
SELECT COUNT(DISTINCT b.id) AS bundles_bloques
FROM bundles b
JOIN bundle_items bi ON bi.bundle_id = b.id
JOIN Serial_Number p ON TRIM(p.serial) = TRIM(bi.product_serial)
WHERE p.deleted_at IS NULL
  AND p.statut = 'Non conforme'
"""


def test_la_requete_de_diagnostic_compte_les_series_sans_qc_ok(mariadb_session, user):
    """Vérifie la requête du §7 sur des cas semés exprès : elle compte ce qu'il faut
    et rien d'autre."""
    from sqlalchemy import text

    avant = int(mariadb_session.execute(text(DIAGNOSTIC_SERIES_SANS_QC_OK)).scalar_one())
    # 3 incohérentes : fabriqué sans QC du tout, en stock avec QC en attente,
    # fabriqué avec un QC KO.
    _seed(mariadb_session, serial=_serial(), quality=None)
    _seed(mariadb_session, serial=_serial(), quality=QUALITY_PENDING)
    _seed(mariadb_session, serial=_serial(), emplacement=None, quality="ko")
    # 3 saines, qui ne doivent PAS être comptées : conforme, non affectée, amont.
    _seed(mariadb_session, serial=_serial(), quality=QUALITY_OK)
    _seed(
        mariadb_session,
        serial=_serial(),
        statut=UNASSIGNED_STATUS,
        emplacement=None,
        produit=UNASSIGNED_PRODUCT,
        quality=None,
    )
    _seed(
        mariadb_session,
        serial=_serial(),
        statut=QUALITY_IN_PROGRESS_STATUS,
        emplacement=None,
        quality=None,
    )

    apres = int(mariadb_session.execute(text(DIAGNOSTIC_SERIES_SANS_QC_OK)).scalar_one())
    assert apres - avant == 3


def test_la_requete_de_diagnostic_compte_les_bundles_avec_un_non_conforme(
    mariadb_session, user
):
    """Même exercice pour la seconde requête du §7."""
    from sqlalchemy import text

    avant = int(mariadb_session.execute(text(DIAGNOSTIC_BUNDLES_AVEC_NON_CONFORME)).scalar_one())
    sain = _seed(mariadb_session, serial=_serial())
    mauvais = _seed(mariadb_session, serial=_serial(), statut=NON_CONFORMING_STATUS)
    _bundle(mariadb_session, user, [sain, mauvais], "Colis diagnostic bloque")
    _bundle(mariadb_session, user, [_seed(mariadb_session, serial=_serial())], "Colis diagnostic sain")

    apres = int(mariadb_session.execute(text(DIAGNOSTIC_BUNDLES_AVEC_NON_CONFORME)).scalar_one())
    assert apres - avant == 1


def test_un_bundle_vide_n_est_plus_propose_ni_expediable(mariadb_session, user):
    """Le bundle survit à la perte de son dernier élément : il n'est pas supprimé,
    il cesse simplement d'être proposé — et le déplier ne produit rien."""
    serial = _seed(mariadb_session, serial=_serial())
    bundle_serial = _bundle(mariadb_session, user, [serial], "Colis bientot vide")
    BundleRepository(mariadb_session).remove_product(serial)
    mariadb_session.commit()

    assert mariadb_session.scalar(select(Bundle).where(Bundle.serial == bundle_serial)) is not None
    assert (
        mariadb_session.scalars(
            select(BundleItem).join(Bundle, Bundle.id == BundleItem.bundle_id).where(
                Bundle.serial == bundle_serial
            )
        ).all()
        == []
    )
    assert _stock_bundle(mariadb_session, bundle_serial) is None
    preparation = preparer_expedition(mariadb_session, [], [bundle_serial])
    assert preparation.ok  # rien à refuser…
    assert preparation.all_serials == []  # …et rien à expédier
