"""Jouer une migration ne doit PAS éteindre les journaux de l'application (R-3, lot G).

Le piège
--------
``logging.config.fileConfig`` a ``disable_existing_loggers=True`` par DÉFAUT. Tout
logger déjà créé — et l'application en crée à l'import de chaque module — passe
donc à ``disabled = True`` dès qu'un environnement Alembic appelle ``fileConfig``.

Conséquence observée : en suite complète, le PREMIER test qui touche à Alembic
éteignait les journaux pour **tout le reste de la session**. Deux tests portent
encore la trace du contournement (``tests/test_permission_resolver.py`` et
``tests/test_users_change_role.py`` réactivent leur logger à la main avant
d'asserter dessus) — le symptôme était connu, la cause ne l'était pas.

Ce que ce fichier prouve
------------------------
1. **Le piège est réel avec l'``alembic.ini`` de CE dépôt** (et pas seulement en
   théorie) : le même appel, sans le drapeau, désactive un logger existant.
   C'est la CONTRE-ÉPREUVE : sans elle, le point 2 ne prouverait rien, puisqu'un
   ``fileConfig`` inoffensif rendrait le drapeau inutile.
2. **Les QUATRE environnements Alembic passent le drapeau** : principal, miroir,
   portail, Legacy. Un seul oublié suffirait à ramener le défaut, et les quatre
   partagent le même ``alembic.ini`` (cf. ``scripts/_alembic_runner.py``).

Ce que ce fichier NE prouve PAS
-------------------------------
Il ne joue aucune migration réelle : il n'établit donc pas de bout en bout qu'un
``migrate upgrade`` en production conserve les journaux. Il prouve la cause
(``fileConfig`` désactive) et son traitement (le drapeau est passé partout), ce
qui est vérifiable sans Docker. La preuve de bout en bout serait un test
d'intégration MariaDB, hors périmètre de ce lot.
"""

from __future__ import annotations

import ast
import contextlib
import logging
import pathlib
from logging.config import fileConfig

import pytest

_ROOT = pathlib.Path(__file__).resolve().parents[1]
_ALEMBIC_INI = _ROOT / "alembic.ini"

# Les QUATRE environnements Alembic du projet. Le libellé sert au message d'échec.
ALEMBIC_ENVS: tuple[tuple[str, pathlib.Path], ...] = (
    ("principal", _ROOT / "alembic" / "env.py"),
    ("miroir", _ROOT / "alembic" / "mirror" / "env.py"),
    ("portail", _ROOT / "alembic" / "portal" / "env.py"),
    ("legacy", _ROOT / "alembic" / "legacy" / "env.py"),
)


@contextlib.contextmanager
def _isolated_logging_state():
    """Restaure INTÉGRALEMENT l'état du module ``logging`` en sortie de bloc.

    ``fileConfig`` agit sur l'état GLOBAL : il désactive les loggers existants et
    remplace les handlers de la racine. Sans ce confinement, ce fichier de test
    infligerait à la suite exactement le défaut qu'il dénonce — le premier test
    d'ici éteindrait les journaux pour tout le reste de la session.

    On restaure : le drapeau ``disabled`` de chaque logger existant (y compris
    ceux créés pendant le bloc), et les handlers / le niveau de la racine.
    """

    manager_dict = logging.Logger.manager.loggerDict
    avant = {
        nom: logger.disabled
        for nom, logger in list(manager_dict.items())
        if isinstance(logger, logging.Logger)
    }
    racine = logging.getLogger()
    handlers_avant = list(racine.handlers)
    niveau_avant = racine.level
    racine_disabled_avant = racine.disabled
    try:
        yield
    finally:
        for nom, logger in list(manager_dict.items()):
            if isinstance(logger, logging.Logger):
                # Un logger créé PENDANT le bloc n'était pas désactivé avant :
                # on le rend actif plutôt que de le laisser dans l'état imposé.
                logger.disabled = avant.get(nom, False)
        racine.handlers = handlers_avant
        racine.level = niveau_avant
        racine.disabled = racine_disabled_avant


# --- 1) CONTRE-ÉPREUVE : le piège est réel avec l'alembic.ini du dépôt -------


def test_fileConfig_without_the_flag_really_disables_existing_loggers():
    """Sans ``disable_existing_loggers=False``, un logger existant est éteint.

    Si ce test échoue un jour, c'est que l'``alembic.ini`` n'a plus de section
    ``[loggers]`` (ou que la stdlib a changé) : le drapeau serait alors devenu
    inutile, et le garde-fou ci-dessous n'aurait plus de raison d'être.
    """

    with _isolated_logging_state():
        temoin = logging.getLogger("test.r3.temoin.defaut")
        temoin.disabled = False
        assert not temoin.disabled, "Point de départ invalide : le témoin est déjà éteint."

        fileConfig(str(_ALEMBIC_INI))  # défaut = disable_existing_loggers=True

        assert temoin.disabled, (
            "Le piège n'est PAS reproduit avec alembic.ini : ``fileConfig`` sans "
            "drapeau n'a pas désactivé le logger témoin. Vérifiez que alembic.ini "
            "porte bien une section [loggers] — sinon le correctif R-3 et le "
            "garde-fou qui suit n'ont plus d'objet."
        )


def test_fileConfig_with_the_flag_preserves_existing_loggers():
    """Avec le drapeau — donc tel que les 4 env.py l'appellent — le logger survit."""

    with _isolated_logging_state():
        temoin = logging.getLogger("test.r3.temoin.corrige")
        temoin.disabled = False

        fileConfig(str(_ALEMBIC_INI), disable_existing_loggers=False)

        assert not temoin.disabled, (
            "Même avec ``disable_existing_loggers=False``, le logger témoin a été "
            "désactivé : le correctif R-3 ne suffirait pas et il faut chercher "
            "ailleurs (handlers, propagation)."
        )


# --- 2) GARDE-FOU : les quatre environnements passent le drapeau -------------


def _fileconfig_calls(path: pathlib.Path) -> list[ast.Call]:
    """Appels à ``fileConfig`` trouvés dans le module, par analyse syntaxique.

    AST plutôt que recherche de texte : un appel commenté ou une chaîne de
    caractères ne doit pas compter pour un appel réel, et inversement un appel
    réparti sur plusieurs lignes doit être vu.
    """

    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    calls: list[ast.Call] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
        if name == "fileConfig":
            calls.append(node)
    return calls


@pytest.mark.parametrize(
    "libelle,chemin", ALEMBIC_ENVS, ids=[nom for nom, _ in ALEMBIC_ENVS]
)
def test_every_alembic_env_disables_the_logger_purge(libelle, chemin):
    """Les 4 ``env.py`` appellent ``fileConfig(..., disable_existing_loggers=False)``."""

    assert chemin.is_file(), (
        f"Environnement Alembic « {libelle} » introuvable : {chemin}. S'il a été "
        "déplacé, mettez ALEMBIC_ENVS à jour — sinon ce garde-fou cesserait "
        "silencieusement de couvrir cet environnement."
    )

    calls = _fileconfig_calls(chemin)
    assert calls, (
        f"Environnement « {libelle} » ({chemin.name}) : aucun appel à "
        "``fileConfig`` trouvé. Si la journalisation Alembic a été retirée, "
        "retirez aussi cette entrée d'ALEMBIC_ENVS."
    )

    for call in calls:
        drapeau = next(
            (kw for kw in call.keywords if kw.arg == "disable_existing_loggers"),
            None,
        )
        assert drapeau is not None, (
            f"Environnement « {libelle} » ({chemin}:{call.lineno}) : "
            "``fileConfig`` est appelé SANS ``disable_existing_loggers=False``.\n"
            "Le défaut de la stdlib est True : jouer une migration éteindrait "
            "tous les loggers déjà créés, et les journaux disparaîtraient pour le "
            "reste du processus."
        )
        assert isinstance(drapeau.value, ast.Constant) and drapeau.value.value is False, (
            f"Environnement « {libelle} » ({chemin}:{call.lineno}) : "
            "``disable_existing_loggers`` doit valoir littéralement ``False`` "
            f"(trouvé : {ast.dump(drapeau.value)})."
        )


def test_guard_covers_every_env_file_present_in_the_repository():
    """Aucun ``env.py`` Alembic ne doit échapper à la liste ALEMBIC_ENVS.

    Sans ce test, l'ajout d'une cinquième chaîne Alembic (une nouvelle base)
    passerait sous le radar : le garde-fou resterait vert en ne regardant que
    les quatre environnements historiques.
    """

    trouves = {path.resolve() for path in (_ROOT / "alembic").rglob("env.py")}
    couverts = {chemin.resolve() for _libelle, chemin in ALEMBIC_ENVS}
    manquants = sorted(str(path.relative_to(_ROOT)) for path in trouves - couverts)
    assert not manquants, (
        "Des environnements Alembic ne sont pas couverts par ce garde-fou : "
        f"{', '.join(manquants)}. Ajoutez-les à ALEMBIC_ENVS."
    )
