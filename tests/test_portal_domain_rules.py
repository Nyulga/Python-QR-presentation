"""Règles pures du domaine portail (``app/domain/portal/rules.py``).

Tests SANS base ni framework : normalisation d'identifiant, génération/hash de
tokens, empreintes poivrées, masquage de série, mots de passe temporaires.
"""

from __future__ import annotations

import re

from app.core.security import validate_password_strength
from app.domain.portal import rules


def test_normalize_username_trim_et_minuscules():
    assert rules.normalize_username("  UsAp  ") == "usap"
    assert rules.normalize_username(None) == ""
    assert rules.normalize_username(42) == "42"


def test_is_valid_username_formats():
    # Valides (déjà normalisés) : 3-100 caractères a-z 0-9 . _ -
    assert rules.is_valid_username("usap")
    assert rules.is_valid_username("client-01")
    assert rules.is_valid_username("a.b_c")
    assert rules.is_valid_username("0abc")
    # Invalides : trop court, préfixe non alphanumérique, majuscules (la
    # validation s'applique APRÈS normalisation), espaces, vide, trop long.
    assert not rules.is_valid_username("ab")
    assert not rules.is_valid_username("-abc")
    assert not rules.is_valid_username(".abc")
    assert not rules.is_valid_username("USAP")
    assert not rules.is_valid_username("a b")
    assert not rules.is_valid_username("")
    assert not rules.is_valid_username("a" * 101)
    assert rules.is_valid_username("a" * 100)


def test_generate_session_token_aleatoire_et_long():
    tokens = {rules.generate_session_token() for _ in range(100)}
    assert len(tokens) == 100  # unicité
    assert all(len(token) >= 40 for token in tokens)  # 256 bits urlsafe


def test_hash_session_token_stable_64_hex():
    token = "abc-def"
    once = rules.hash_session_token(token)
    assert once == rules.hash_session_token(token)
    assert re.fullmatch(r"[0-9a-f]{64}", once)
    assert once != rules.hash_session_token("abc-deg")


def test_hash_fingerprint_poivre_et_nullable():
    assert rules.hash_fingerprint(None, "pepper") is None
    assert rules.hash_fingerprint("", "pepper") is None
    assert rules.hash_fingerprint("   ", "pepper") is None
    a = rules.hash_fingerprint("192.168.0.10", "pepper-1")
    b = rules.hash_fingerprint("192.168.0.10", "pepper-1")
    c = rules.hash_fingerprint("192.168.0.10", "pepper-2")
    assert a == b  # stable à poivre égal (corrélation possible en audit)
    assert a != c  # un autre poivre casse toute table précalculée
    assert a is not None and re.fullmatch(r"[0-9a-f]{64}", a)


def test_generate_opaque_id_uuid4():
    values = {rules.generate_opaque_id() for _ in range(50)}
    assert len(values) == 50
    assert all(
        re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", v)
        for v in values
    )


def test_mask_serial_jamais_la_serie_complete():
    assert rules.mask_serial("MUZA-000189") == "MU***89"
    assert rules.mask_serial("ABCDE") == "AB***DE"
    assert rules.mask_serial("ABCD") == "***"
    assert rules.mask_serial("AB") == "***"
    assert rules.mask_serial("") == "***"


def test_generate_temporary_password_conforme_politique():
    passwords = {rules.generate_temporary_password() for _ in range(25)}
    assert len(passwords) == 25  # unicité
    for password in passwords:
        assert len(password) == 16
        # La politique du projet (12+/4 classes) doit passer sans grief.
        assert validate_password_strength(password) == []


def test_generate_temporary_password_refuse_longueur_faible():
    import pytest

    with pytest.raises(ValueError):
        rules.generate_temporary_password(8)


def test_utc_now_naif():
    assert rules.utc_now().tzinfo is None
