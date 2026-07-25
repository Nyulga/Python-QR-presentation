"""Domaine SAV / RMA (lot S1) : vocabulaire, machine à états, numérotation, pureté.

Tests PURS (aucune base, aucun réseau, aucun Docker). Ils verrouillent le socle
sur lequel s'appuieront les lots S2 à S7 :

1. **Vocabulaire** : les listes de la fiche mission, à l'identique, chacune avec
   son libellé français.
2. **Machine à états** : la matrice 12×12 EXHAUSTIVE — les 144 couples sont
   énumérés et chacun est explicitement autorisé ou refusé, plus les trois
   règles transverses (annulation, résolution obligatoire, réouverture).
3. **Numérotation** : format, élargissement au-delà de 999999, clés annualisées
   distinctes, relecture, refus des valeurs aberrantes.
4. **Pureté du paquet** : contrôle d'imports par AST — ``app/domain/rma/`` ne
   dépend d'aucun framework, ORM ni configuration (patron du lot R2 sur
   ``app/domain/labels``).
"""

from __future__ import annotations

import ast
import pathlib

import pytest

from app.domain import rma
from app.domain.rma import constants, numbering, state_machine
from app.domain.rma.errors import (
    InvalidRmaNumberError,
    ResolutionRequiredError,
    RmaDomainError,
    TransitionNotAllowedError,
    UnknownStatusError,
)

_RMA_PACKAGE = pathlib.Path(__file__).resolve().parents[1] / "app" / "domain" / "rma"


# ---------------------------------------------------------------------------
# 1) Vocabulaire figé (fiche mission)
# ---------------------------------------------------------------------------

_EXPECTED_STATUSES = (
    "DRAFT",
    "OPEN",
    "WAITING_FOR_RECEPTION",
    "RECEIVED",
    "UNDER_DIAGNOSIS",
    "IN_REPAIR",
    "WAITING_FOR_CUSTOMER",
    "WAITING_FOR_PART",
    "READY_TO_RETURN",
    "SHIPPED",
    "CLOSED",
    "CANCELLED",
)

_EXPECTED_RESOLUTIONS = (
    "REPAIRED",
    "REPLACED",
    "REFUNDED",
    "NO_FAULT_FOUND",
    "OUT_OF_WARRANTY",
    "UNREPAIRABLE",
    "RETURNED_WITHOUT_ACTION",
)


def test_les_douze_statuts_de_la_mission_dans_l_ordre():
    assert constants.STATUSES == _EXPECTED_STATUSES
    assert len(constants.STATUSES) == 12


def test_les_sept_resolutions_de_la_mission():
    assert constants.RESOLUTIONS == _EXPECTED_RESOLUTIONS
    assert len(constants.RESOLUTIONS) == 7


def test_priorites_et_defaut():
    assert constants.PRIORITIES == ("LOW", "NORMAL", "HIGH", "URGENT")
    assert constants.DEFAULT_PRIORITY == "NORMAL"


def test_origines_incluent_public_form_pour_la_conversion_des_demandes_sav():
    # PUBLIC_FORM est un AJOUT volontaire à la liste de la mission : c'est
    # l'origine des dossiers issus du formulaire /sav conservé (décision PO D2).
    assert set(constants.ORIGINS) == {
        "INTERNAL",
        "CUSTOMER",
        "PHONE",
        "EMAIL",
        "MOBILE_APP",
        "CUSTOMER_PORTAL",
        "PUBLIC_FORM",
        "OTHER",
    }
    assert constants.DEFAULT_ORIGIN == "INTERNAL"


@pytest.mark.parametrize(
    ("values", "labels", "reader"),
    [
        (constants.STATUSES, constants.STATUS_LABELS, constants.status_label),
        (constants.PRIORITIES, constants.PRIORITY_LABELS, constants.priority_label),
        (constants.ORIGINS, constants.ORIGIN_LABELS, constants.origin_label),
        (constants.RESOLUTIONS, constants.RESOLUTION_LABELS, constants.resolution_label),
        (constants.EVENT_TYPES, constants.EVENT_LABELS, constants.event_label),
        (constants.VISIBILITIES, constants.VISIBILITY_LABELS, None),
        (constants.ATTACHMENT_KINDS, constants.ATTACHMENT_KIND_LABELS, None),
    ],
)
def test_chaque_valeur_technique_a_un_libelle_francais(values, labels, reader):
    assert set(labels) == set(values), "libellé manquant ou en trop"
    for value in values:
        assert labels[value].strip(), f"libellé vide pour {value}"
        if reader is not None:
            assert reader(value) == labels[value]


def test_libelles_specifies_par_la_mission():
    assert constants.status_label("WAITING_FOR_RECEPTION") == "En attente de réception"
    assert constants.status_label("READY_TO_RETURN") == "Prêt à retourner"
    assert constants.resolution_label("NO_FAULT_FOUND") == "Aucun défaut constaté"
    assert constants.resolution_label("RETURNED_WITHOUT_ACTION") == "Retourné sans intervention"
    assert constants.priority_label("URGENT") == "Urgente"


def test_libelle_inconnu_retombe_sur_la_valeur_brute():
    # Jamais de KeyError en affichage : une valeur héritée inconnue s'affiche
    # telle quelle plutôt que de casser une page.
    assert constants.status_label("MYSTERE") == "MYSTERE"
    assert constants.event_label("rien.du.tout") == "rien.du.tout"


def test_statuts_actifs_et_terminaux_forment_une_partition():
    assert constants.TERMINAL_STATUSES == {"CLOSED", "CANCELLED"}
    assert constants.ACTIVE_STATUSES | constants.TERMINAL_STATUSES == set(constants.STATUSES)
    assert not (constants.ACTIVE_STATUSES & constants.TERMINAL_STATUSES)
    assert len(constants.ACTIVE_STATUSES) == 10


def test_types_d_evenements_couvrent_les_faits_de_la_mission():
    # Création, modification infos, ajout/retrait produit, changement statut,
    # changement priorité, affectation, réception, diagnostic, commentaire,
    # pièce jointe ajoutée/supprimée, étiquette générée, clôture, annulation,
    # réouverture — 16 faits ; + lien public régénéré / révoqué (S4) = 18.
    assert len(constants.EVENT_TYPES) == 18
    assert len(set(constants.EVENT_TYPES)) == 18
    assert constants.EVENT_TOKEN_REGENERATED in constants.EVENT_TYPES
    assert constants.EVENT_TOKEN_REVOKED in constants.EVENT_TYPES


# ---------------------------------------------------------------------------
# 2) Machine à états — matrice 12×12 EXHAUSTIVE
# ---------------------------------------------------------------------------

# Table de référence RECOPIÉE DEPUIS LA FICHE MISSION (volontairement écrite à
# la main, indépendamment de l'implémentation : si les deux dérivent, le test
# casse — c'est tout l'intérêt).
_MISSION_NOMINAL = {
    "DRAFT": {"OPEN"},
    "OPEN": {"WAITING_FOR_RECEPTION", "RECEIVED"},
    "WAITING_FOR_RECEPTION": {"RECEIVED"},
    "RECEIVED": {"UNDER_DIAGNOSIS"},
    "UNDER_DIAGNOSIS": {
        "IN_REPAIR",
        "WAITING_FOR_CUSTOMER",
        "WAITING_FOR_PART",
        "READY_TO_RETURN",
    },
    "IN_REPAIR": {"WAITING_FOR_CUSTOMER", "WAITING_FOR_PART", "READY_TO_RETURN"},
    "WAITING_FOR_CUSTOMER": {"UNDER_DIAGNOSIS", "IN_REPAIR"},
    "WAITING_FOR_PART": {"IN_REPAIR"},
    "READY_TO_RETURN": {"SHIPPED", "CLOSED"},
    "SHIPPED": {"CLOSED"},
    "CLOSED": set(),
    "CANCELLED": set(),
}


def _expected_allowed(current: str) -> set[str]:
    """Cibles attendues = nominal + annulation (hors terminal) + réouverture."""
    targets = set(_MISSION_NOMINAL[current])
    if current not in {"CLOSED", "CANCELLED"}:
        targets.add("CANCELLED")
    if current == "CLOSED":
        targets.add("UNDER_DIAGNOSIS")
    return targets


# Les 144 couples, un cas de test par couple : chacun est explicitement
# autorisé ou refusé, aucun n'est laissé implicite.
_ALL_PAIRS = [(a, b) for a in _EXPECTED_STATUSES for b in _EXPECTED_STATUSES]


@pytest.mark.parametrize(("current", "target"), _ALL_PAIRS)
def test_matrice_12x12_exhaustive(current, target):
    expected = target in _expected_allowed(current)
    # ``has_resolution=True`` : on teste ici la TOPOLOGIE du graphe seule ; la
    # règle « clôture sans résolution » a ses propres tests ci-dessous.
    assert state_machine.can_transition(current, target, has_resolution=True) is expected
    if expected:
        state_machine.assert_transition(current, target, has_resolution=True)
    else:
        with pytest.raises(TransitionNotAllowedError):
            state_machine.assert_transition(current, target, has_resolution=True)


def test_la_matrice_couvre_bien_144_couples_dont_29_autorises():
    # Garde-fou sur le test lui-même : si un statut disparaissait, la
    # paramétrisation rétrécirait sans que rien n'échoue.
    assert len(_ALL_PAIRS) == 144
    autorises = sum(1 for a, b in _ALL_PAIRS if b in _expected_allowed(a))
    assert autorises == 29
    assert sum(len(t) for t in state_machine.ALLOWED_TRANSITIONS.values()) == 29


def test_aucun_statut_ne_transite_vers_lui_meme():
    for status in _EXPECTED_STATUSES:
        assert not state_machine.can_transition(status, status)


@pytest.mark.parametrize("current", [s for s in _EXPECTED_STATUSES if s not in ("CLOSED", "CANCELLED")])
def test_annulation_possible_depuis_tout_statut_non_terminal(current):
    assert state_machine.can_transition(current, "CANCELLED")


@pytest.mark.parametrize("current", ["CLOSED", "CANCELLED"])
def test_annulation_impossible_depuis_un_statut_terminal(current):
    assert not state_machine.can_transition(current, "CANCELLED")
    with pytest.raises(TransitionNotAllowedError):
        state_machine.assert_transition(current, "CANCELLED")


@pytest.mark.parametrize("current", ["READY_TO_RETURN", "SHIPPED"])
def test_cloture_exige_une_resolution(current):
    assert state_machine.can_transition(current, "CLOSED", has_resolution=True)
    assert not state_machine.can_transition(current, "CLOSED", has_resolution=False)
    with pytest.raises(ResolutionRequiredError):
        state_machine.assert_transition(current, "CLOSED", has_resolution=False)


def test_resolution_requise_est_une_transition_refusee():
    # Un appelant qui ne veut pas distinguer les deux cas attrape la classe mère.
    with pytest.raises(TransitionNotAllowedError):
        state_machine.assert_transition("SHIPPED", "CLOSED", has_resolution=False)
    assert issubclass(ResolutionRequiredError, TransitionNotAllowedError)
    assert issubclass(TransitionNotAllowedError, RmaDomainError)


def test_l_absence_de_resolution_ne_bloque_que_la_cloture():
    # Aucune autre transition n'est affectée par ce paramètre.
    for current, target in _ALL_PAIRS:
        if target == "CLOSED":
            continue
        assert state_machine.can_transition(
            current, target, has_resolution=False
        ) == state_machine.can_transition(current, target, has_resolution=True)


def test_reouverture_uniquement_vers_under_diagnosis():
    assert state_machine.allowed_transitions("CLOSED") == frozenset({"UNDER_DIAGNOSIS"})
    assert state_machine.is_reopening("CLOSED", "UNDER_DIAGNOSIS")
    assert not state_machine.is_reopening("CLOSED", "OPEN")
    assert not state_machine.is_reopening("SHIPPED", "UNDER_DIAGNOSIS")
    assert state_machine.REOPEN_TARGET_STATUS == "UNDER_DIAGNOSIS"


def test_un_dossier_annule_est_un_cul_de_sac():
    assert state_machine.allowed_transitions("CANCELLED") == frozenset()


def test_terminal_et_actif():
    assert state_machine.is_terminal("CLOSED")
    assert state_machine.is_terminal("CANCELLED")
    assert not state_machine.is_terminal("OPEN")
    assert state_machine.is_active("OPEN")
    assert not state_machine.is_active("CLOSED")
    # Terminal ≠ immuable : un dossier clôturé reste rouvrable.
    assert state_machine.can_transition("CLOSED", "UNDER_DIAGNOSIS")


@pytest.mark.parametrize(
    "call",
    [
        lambda: state_machine.can_transition("PAS_UN_STATUT", "OPEN"),
        lambda: state_machine.can_transition("OPEN", "PAS_UN_STATUT"),
        lambda: state_machine.assert_transition("PAS_UN_STATUT", "OPEN"),
        lambda: state_machine.assert_transition("OPEN", "PAS_UN_STATUT"),
        lambda: state_machine.allowed_transitions("PAS_UN_STATUT"),
        lambda: state_machine.is_terminal("PAS_UN_STATUT"),
        lambda: state_machine.can_transition("", "OPEN"),
        lambda: state_machine.can_transition("open", "RECEIVED"),  # casse ≠ tolérée
    ],
)
def test_statut_inconnu_leve_plutot_que_de_refuser_silencieusement(call):
    with pytest.raises(UnknownStatusError):
        call()


def test_is_known_status_ne_leve_jamais():
    assert state_machine.is_known_status("OPEN")
    assert not state_machine.is_known_status("PAS_UN_STATUT")
    assert not state_machine.is_known_status("")


def test_l_erreur_de_transition_porte_les_deux_statuts():
    with pytest.raises(TransitionNotAllowedError) as info:
        state_machine.assert_transition("DRAFT", "SHIPPED")
    assert info.value.current == "DRAFT"
    assert info.value.target == "SHIPPED"
    assert "DRAFT" in str(info.value) and "SHIPPED" in str(info.value)


def test_tout_statut_actif_mene_a_une_cloture_ou_une_annulation():
    # Propriété de vivacité : aucun statut ACTIF n'est un piège duquel on ne
    # pourrait plus sortir (parcours en largeur du graphe).
    for depart in constants.ACTIVE_STATUSES:
        vus, pile = set(), [depart]
        while pile:
            courant = pile.pop()
            if courant in vus:
                continue
            vus.add(courant)
            pile.extend(state_machine.ALLOWED_TRANSITIONS[courant])
        assert vus & constants.TERMINAL_STATUSES, f"{depart} n'atteint aucun statut terminal"


# ---------------------------------------------------------------------------
# 3) Numérotation RMA-AAAA-XXXXXX
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("year", "value", "expected"),
    [
        (2026, 1, "RMA-2026-000001"),
        (2026, 123, "RMA-2026-000123"),
        (2026, 999999, "RMA-2026-999999"),
        # Au-delà de 999999 : le numéro s'élargit, il ne tronque pas et ne
        # repart pas à zéro (un doublon serait bien pire qu'un numéro long).
        (2026, 1000000, "RMA-2026-1000000"),
        (2026, 12345678, "RMA-2026-12345678"),
        (2027, 1, "RMA-2027-000001"),
    ],
)
def test_format_du_numero(year, value, expected):
    assert numbering.format_rma_number(year, value) == expected
    assert numbering.is_valid_rma_number(expected)
    assert numbering.parse_rma_number(expected) == (year, value)


def test_padding_minimal_de_six_chiffres():
    assert numbering.RMA_NUMBER_PADDING == 6
    assert len(numbering.format_rma_number(2026, 1).split("-")[-1]) == 6


def test_cles_de_compteur_annualisees_distinctes():
    # C'EST le mécanisme du reset annuel (décision PO D5) : deux années = deux
    # files indépendantes, donc un 000001 par an sans remise à zéro programmée.
    assert numbering.rma_counter_key(2026) == "rma_2026"
    assert numbering.rma_counter_key(2027) == "rma_2027"
    assert numbering.rma_counter_key(2026) != numbering.rma_counter_key(2027)


def test_les_cles_rma_ne_collisionnent_pas_avec_les_compteurs_existants():
    from app.domain.repositories.document_counter import _DOCUMENT_TYPES

    for annee in (2025, 2026, 2027, 2099):
        assert numbering.rma_counter_key(annee) not in _DOCUMENT_TYPES


def test_prefixe_annuel():
    assert numbering.rma_number_prefix(2026) == "RMA-2026-"
    assert numbering.format_rma_number(2026, 7).startswith(numbering.rma_number_prefix(2026))


@pytest.mark.parametrize(
    "invalide",
    [
        "",
        None,
        "RMA-2026-00012",  # 5 chiffres : sous le padding minimal
        "RMA-202-000123",  # année sur 3 chiffres
        "RMA-2026-ABCDEF",
        "rma-2026-000123",  # minuscules
        "RMA2026000123",  # sans tirets
        "RMA-2026-000123 ",  # espace résiduel
        " RMA-2026-000123",
        "XXX-2026-000123",
        "RMA-2026-000123-1",
    ],
)
def test_numero_malforme_refuse(invalide):
    assert not numbering.is_valid_rma_number(invalide)
    with pytest.raises(InvalidRmaNumberError):
        numbering.parse_rma_number(invalide)


@pytest.mark.parametrize("value", [0, -1, -1000])
def test_rang_nul_ou_negatif_refuse(value):
    with pytest.raises(InvalidRmaNumberError):
        numbering.format_rma_number(2026, value)


@pytest.mark.parametrize("year", [0, 26, 999, 10000, -2026])
def test_annee_hors_format_quatre_chiffres_refusee(year):
    with pytest.raises(InvalidRmaNumberError):
        numbering.format_rma_number(year, 1)
    with pytest.raises(InvalidRmaNumberError):
        numbering.rma_counter_key(year)


def test_extraction_du_rang_ignore_les_autres_annees_et_les_lignes_corrompues():
    # Utilisé au démarrage à froid du compteur : une donnée aberrante ne doit
    # pas empêcher l'ouverture d'un nouveau dossier.
    assert numbering.extract_number_value("RMA-2026-000042", 2026) == 42
    assert numbering.extract_number_value("RMA-2027-000042", 2026) is None
    assert numbering.extract_number_value("n'importe quoi", 2026) is None
    assert numbering.extract_number_value(None, 2026) is None
    assert numbering.extract_number_value("", 2026) is None


# ---------------------------------------------------------------------------
# 4) Pureté du paquet (contrôle d'imports par AST — patron lot R2)
# ---------------------------------------------------------------------------

# Aucun de ces modules ne doit apparaître dans un import de ``app/domain/rma/``.
# Le paquet doit rester testable sans base, sans configuration et sans horloge
# imposée : c'est ce qui permet de le réutiliser tel quel côté API mobile, web,
# ou dans un futur service de projection.
_IMPORTS_INTERDITS = {
    "sqlalchemy",
    "fastapi",
    "starlette",
    "pydantic",
    "jinja2",
    "alembic",
    "reportlab",
    "app.core.config",
    "app.core.database",
    "app.domain.models",
    "app.domain.repositories",
    "app.application",
    "app.web",
    "app.api",
}


def _modules_importes(chemin: pathlib.Path) -> set[str]:
    arbre = ast.parse(chemin.read_text(encoding="utf-8"), filename=str(chemin))
    modules: set[str] = set()
    # ``ast.walk`` (et pas seulement ``tree.body``) : un import différé au fond
    # d'une fonction contournerait le garde-fou aussi sûrement qu'un import de
    # tête. Le paquet n'a aucune raison d'en avoir.
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Import):
            modules.update(alias.name for alias in noeud.names)
        elif isinstance(noeud, ast.ImportFrom) and noeud.module:
            modules.add(noeud.module)
    return modules


def test_le_paquet_rma_reste_pur():
    fichiers = sorted(_RMA_PACKAGE.glob("*.py"))
    assert fichiers, "paquet app/domain/rma introuvable"
    for module in fichiers:
        importes = _modules_importes(module)
        for interdit in _IMPORTS_INTERDITS:
            fautifs = {m for m in importes if m == interdit or m.startswith(interdit + ".")}
            assert not fautifs, f"{module.name} importe {sorted(fautifs)} (paquet impur)"


def test_le_paquet_rma_n_importe_que_lui_meme_et_la_stdlib():
    for module in sorted(_RMA_PACKAGE.glob("*.py")):
        for importe in _modules_importes(module):
            if importe.startswith("app"):
                assert importe.startswith("app.domain.rma"), (
                    f"{module.name} sort du paquet : {importe}"
                )


def test_aucune_horloge_dans_le_paquet():
    # L'année de numérotation est TOUJOURS un paramètre : un ``date.today()``
    # caché rendrait le passage d'année intestable.
    sources = "\n".join(m.read_text(encoding="utf-8") for m in _RMA_PACKAGE.glob("*.py"))
    for interdit in ("date.today(", "datetime.now(", "datetime.utcnow(", "time.time("):
        assert interdit not in sources, f"horloge implicite dans le paquet rma : {interdit}"


def test_la_surface_publique_du_paquet_est_reexportee():
    # ``from app.domain.rma import X`` doit suffire aux couches supérieures.
    for nom in rma.__all__:
        assert hasattr(rma, nom), f"{nom} déclaré dans __all__ mais absent"
    assert rma.STATUSES == constants.STATUSES
    assert rma.assert_transition is state_machine.assert_transition
    assert rma.format_rma_number is numbering.format_rma_number
