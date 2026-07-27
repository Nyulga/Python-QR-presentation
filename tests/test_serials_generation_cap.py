"""Plafond de generation des numeros de serie (lot R2) : 10 caracteres maximum.

Une serie plus longue ne tient plus lisiblement sur l'etiquette L6008 : le rendu
reduit la police pour ne jamais mordre sur le QR, donc au-dela du plafond le
texte imprime devient trop petit. On bloque a la source, sur les DEUX canaux
(web ``generer_numeros_serie`` et mobile ``generer_numeros_serie_mobile``), avec
le MEME message.

Exerce SANS demarrer l'application ni MariaDB (SKILL §17) : session SQLite en
memoire + un utilisateur, on appelle le cas d'usage et on verifie l'effet metier
(series inserees ou refus complet, sans generation partielle).
"""

from __future__ import annotations

import pytest

from app.domain.services.serial_service import (
    MAX_SERIAL_LENGTH,
    SERIAL_LENGTH_ERROR,
    legacy_floor_error,
)


@pytest.fixture()
def gen_env(sqlite_session_factory):
    """Session SQLite + un utilisateur admin."""
    from app.domain.models import User

    db = sqlite_session_factory()
    user = User(username="gen_op", role="admin", password_hash="x")
    db.add(user)
    db.commit()
    try:
        yield db, user
    finally:
        db.close()


def _serials(db):
    from app.domain.models import Product

    return sorted(serial for (serial,) in db.query(Product.serial).all())


def _generer_web(db, user, **form):
    from app.application.serials import generer_numeros_serie

    return generer_numeros_serie(db, user, form)


def _generer_mobile(db, user, **data):
    from app.application.serials.generation import generer_numeros_serie_mobile

    return generer_numeros_serie_mobile(db, user, data)


# --------------------------------------------------------------------------- #
# Canal web                                                                    #
# --------------------------------------------------------------------------- #
def test_web_without_prefix_applies_the_default_prefix(gen_env):
    """Champ prefixe vide : le prefixe par defaut ``IN-`` s'applique.

    Remplace l'ancienne numerotation nue (``0000001``), seule forme sans aucune
    signature et recouvrant celle des numeros de cellules du parc historique.
    """
    db, user = gen_env
    serials, errors, _gen_id = _generer_web(db, user, prefixe="", numero_depart="", quantite="3")

    assert errors == []
    assert serials == ["IN-000001", "IN-000002", "IN-000003"]
    assert all(len(s) <= MAX_SERIAL_LENGTH for s in serials)


def test_web_default_prefix_chains_across_two_generations(gen_env):
    """Le compteur par defaut s'enchaine sans jamais changer de largeur."""
    db, user = gen_env
    _generer_web(db, user, prefixe="", numero_depart="", quantite="2")
    serials, errors, _gen_id = _generer_web(db, user, prefixe="", numero_depart="", quantite="2")

    assert errors == []
    assert serials == ["IN-000003", "IN-000004"]


@pytest.mark.parametrize(
    ("prefix", "attendu"),
    [
        ("PRE", "PRE0000001"),  # prefixe 3 -> 7 chiffres
        ("PREF", "PREF000001"),  # prefixe 4 -> 6 chiffres
        ("PREFIX", "PREFIX0001"),  # prefixe 6 -> 4 chiffres
    ],
)
def test_web_zero_padding_shrinks_with_the_prefix(gen_env, prefix, attendu):
    """Le nombre de zeros de remplissage se reduit AUTOMATIQUEMENT."""
    db, user = gen_env
    serials, errors, _gen_id = _generer_web(
        db, user, prefixe=prefix, numero_depart="", quantite="1"
    )

    assert errors == []
    assert serials == [attendu]
    assert len(attendu) == MAX_SERIAL_LENGTH


def test_web_manual_start_too_long_is_refused(gen_env):
    """Depart manuel produisant > 10 caracteres : refus, message explicite."""
    db, user = gen_env
    serials, errors, gen_id = _generer_web(
        db, user, prefixe="PREF", numero_depart="0000001", quantite="5"
    )

    assert serials == []
    assert gen_id is None
    assert errors == [SERIAL_LENGTH_ERROR]
    # Aucune generation partielle : la base est restee vide (rollback).
    assert _serials(db) == []


def test_web_range_crossing_the_cap_is_refused(gen_env):
    """La plage qui FRANCHIT le plafond en cours de route est refusee en bloc.

    Depart 999999 (6 chiffres, 10 caracteres avec le prefixe) : le 2e numero
    passerait a 1000000 (7 chiffres = 11 caracteres).
    """
    db, user = gen_env

    ok_serials, ok_errors, _ = _generer_web(
        db, user, prefixe="PREF", numero_depart="999999", quantite="1"
    )
    assert ok_errors == []
    assert ok_serials == ["PREF999999"]

    serials, errors, gen_id = _generer_web(
        db, user, prefixe="PREF", numero_depart="999998", quantite="3"
    )
    assert serials == []
    assert gen_id is None
    assert errors == [SERIAL_LENGTH_ERROR]
    # Le seul numero present reste celui de la generation valide precedente.
    assert _serials(db) == ["PREF999999"]


def test_web_prefix_too_long_is_refused(gen_env):
    """Prefixe qui ne laisse plus un seul chiffre : refus, meme message."""
    db, user = gen_env
    serials, errors, gen_id = _generer_web(
        db, user, prefixe="PREFIXE123", numero_depart="", quantite="2"
    )

    assert serials == []
    assert gen_id is None
    assert errors == [SERIAL_LENGTH_ERROR]
    assert _serials(db) == []


def test_web_exactly_ten_characters_is_accepted(gen_env):
    """10 caracteres pile = la limite haute, acceptee."""
    db, user = gen_env
    serials, errors, _gen_id = _generer_web(
        db, user, prefixe="PREF", numero_depart="000001", quantite="2"
    )

    assert errors == []
    assert serials == ["PREF000001", "PREF000002"]


# --------------------------------------------------------------------------- #
# Canal mobile (meme regle, meme message)                                      #
# --------------------------------------------------------------------------- #
def test_mobile_manual_start_too_long_is_refused(gen_env):
    db, user = gen_env
    serials, errors, gen_id = _generer_mobile(
        db, user, prefixe="PREF", numero_depart="0000001", quantite="5"
    )

    assert serials == []
    assert gen_id is None
    assert errors == [SERIAL_LENGTH_ERROR]
    assert _serials(db) == []


def test_mobile_prefix_too_long_is_refused(gen_env):
    db, user = gen_env
    serials, errors, _gen_id = _generer_mobile(
        db, user, prefixe="PREFIXE123", numero_depart="000001", quantite="1"
    )

    assert serials == []
    assert errors == [SERIAL_LENGTH_ERROR]
    assert _serials(db) == []


def test_mobile_range_crossing_the_cap_is_refused(gen_env):
    db, user = gen_env
    serials, errors, _gen_id = _generer_mobile(
        db, user, prefixe="PREF", numero_depart="999999", quantite="2"
    )

    assert serials == []
    assert errors == [SERIAL_LENGTH_ERROR]
    assert _serials(db) == []


def test_mobile_within_the_cap_still_generates(gen_env):
    # ``AB`` et non ``AA`` : ``AA`` est un prefixe du parc historique (Muza), ou
    # un depart a 00001 tombe desormais sous le plancher.
    db, user = gen_env
    serials, errors, gen_id = _generer_mobile(
        db, user, prefixe="AB", numero_depart="00001", quantite="3"
    )

    assert errors == []
    assert gen_id is not None
    assert serials == ["AB00001", "AB00002", "AB00003"]


def test_both_channels_share_the_same_message(gen_env):
    """Le message est unique : une seule regle, deux canaux."""
    db, user = gen_env
    _, web_errors, _ = _generer_web(
        db, user, prefixe="PREF", numero_depart="0000001", quantite="1"
    )
    _, mobile_errors, _ = _generer_mobile(
        db, user, prefixe="PREF", numero_depart="0000001", quantite="1"
    )

    assert web_errors == mobile_errors == [SERIAL_LENGTH_ERROR]
    assert str(MAX_SERIAL_LENGTH) in SERIAL_LENGTH_ERROR


def test_existing_serials_are_never_modified(gen_env):
    """Le plafond ne s'applique qu'aux generations NOUVELLES.

    Une serie trop longue deja en base (parc historique) reste intacte : aucune
    ecriture, aucune troncature — son filet de securite est la reduction
    automatique de police a l'impression.
    """
    from app.domain.models import Product

    db, user = gen_env
    legacy = "LEGACY-PREFIXE-000123"
    db.add(Product(serial=legacy, produit="Historique", statut="Produit fabriqué"))
    db.commit()

    serials, errors, _gen_id = _generer_web(db, user, prefixe="", numero_depart="", quantite="1")

    assert errors == []
    assert serials == ["IN-000001"]
    db.expire_all()
    assert db.query(Product).filter_by(serial=legacy).one().serial == legacy


# --------------------------------------------------------------------------- #
# Plancher du parc historique (prefixes des classeurs Excel non importes)      #
# --------------------------------------------------------------------------- #
def test_web_legacy_prefix_starts_in_the_reserved_block(gen_env):
    """Prefixe historique + depart auto : la generation demarre au plancher."""
    db, user = gen_env
    serials, errors, _gen_id = _generer_web(db, user, prefixe="A", numero_depart="", quantite="2")

    assert errors == []
    assert serials == ["A900001", "A900002"]


def test_web_manual_start_inside_the_legacy_range_is_refused(gen_env):
    """Le contournement par saisie manuelle est ferme.

    Sans ce refus, taper ``A`` + ``000123`` produirait un doublon SILENCIEUX : le
    numero existe dans le classeur Excel, que la base ne connait pas encore.
    """
    db, user = gen_env
    serials, errors, gen_id = _generer_web(
        db, user, prefixe="A", numero_depart="000123", quantite="5"
    )

    assert serials == []
    assert gen_id is None
    assert errors == [legacy_floor_error("A")]
    assert "A900001" in errors[0]
    # Aucune generation partielle.
    assert _serials(db) == []


def test_web_manual_start_at_the_floor_is_accepted(gen_env):
    """Le plancher lui-meme reste utilisable : c'est un depart, pas un mur."""
    db, user = gen_env
    serials, errors, _gen_id = _generer_web(
        db, user, prefixe="A", numero_depart="900001", quantite="2"
    )

    assert errors == []
    assert serials == ["A900001", "A900002"]


def test_both_channels_share_the_same_legacy_floor_message(gen_env):
    """Une seule regle d'integrite, deux canaux, un seul message."""
    db, user = gen_env
    _, web_errors, _ = _generer_web(db, user, prefixe="AA", numero_depart="00001", quantite="1")
    _, mobile_errors, _ = _generer_mobile(
        db, user, prefixe="AA", numero_depart="00001", quantite="1"
    )

    assert web_errors == mobile_errors == [legacy_floor_error("AA")]
    assert _serials(db) == []


def test_free_prefix_is_not_constrained(gen_env):
    """Un prefixe hors parc historique n'est ni plancher ni refuse."""
    db, user = gen_env
    serials, errors, _gen_id = _generer_web(db, user, prefixe="NX", numero_depart="", quantite="1")

    assert errors == []
    assert serials == ["NX0000001"]  # largeur preferee de 7 conservee
