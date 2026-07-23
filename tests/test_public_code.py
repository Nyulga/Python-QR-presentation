"""Code de vérification public série+code (lot R1) — domaine pur.

Vérifie la primitive ``app.domain.services.public_code`` sans HTTP ni base :
alphabet figé sans ambiguïté, dérivation déterministe, insensibilité
casse/espaces de la saisie, isolation par pepper, comparaison sûre.
"""

from __future__ import annotations

import pytest

from app.domain.services.public_code import (
    VERIFICATION_CODE_ALPHABET,
    VERIFICATION_CODE_LENGTH,
    derive_verification_code,
    is_pepper_configured,
    normalize_verification_code,
    verify_verification_code,
)

PEPPER = "pepper-test-value"


# --- Alphabet (constante figée + testée, §7 du brief) -----------------------


def test_alphabet_a_exactement_32_signes_uniques():
    assert len(VERIFICATION_CODE_ALPHABET) == 32
    assert len(set(VERIFICATION_CODE_ALPHABET)) == 32


def test_alphabet_sans_caractere_ambigu():
    # Invariant §7 : aucun O/0 ni I/1 (confusions de lecture sur étiquette).
    for forbidden in ("O", "0", "I", "1"):
        assert forbidden not in VERIFICATION_CODE_ALPHABET


def test_alphabet_est_24_lettres_et_8_chiffres():
    # A-Z MOINS I,O = 24 lettres ; 2-9 = 8 chiffres. (Le brief écrivait « 23
    # lettres » — arithmétique corrigée : 24, cf. note de livraison.)
    letters = [c for c in VERIFICATION_CODE_ALPHABET if c.isalpha()]
    digits = [c for c in VERIFICATION_CODE_ALPHABET if c.isdigit()]
    assert len(letters) == 24
    assert len(digits) == 8
    assert set(digits) == set("23456789")


# --- Dérivation -------------------------------------------------------------


def test_code_longueur_et_alphabet():
    code = derive_verification_code("AA0042", PEPPER)
    assert len(code) == VERIFICATION_CODE_LENGTH == 6
    assert all(c in VERIFICATION_CODE_ALPHABET for c in code)


def test_derivation_deterministe_valeur_figee():
    # Golden lock : tout changement d'algorithme casserait les codes déjà
    # imprimés — ce test doit alerter avant.
    assert derive_verification_code("AA0042", PEPPER) == "RJPK58"
    assert derive_verification_code("BB0007", PEPPER) == "RSQS4C"


def test_saisie_serie_insensible_casse_et_espaces():
    ref = derive_verification_code("AA0042", PEPPER)
    assert derive_verification_code("aa0042", PEPPER) == ref
    assert derive_verification_code("  AA0042  ", PEPPER) == ref
    assert derive_verification_code("  aa0042 ", PEPPER) == ref


def test_peppers_differents_donnent_codes_differents():
    assert derive_verification_code("AA0042", PEPPER) != derive_verification_code(
        "AA0042", "other-pepper"
    )


def test_series_differentes_donnent_codes_differents():
    assert derive_verification_code("AA0042", PEPPER) != derive_verification_code(
        "AA0043", PEPPER
    )


def test_sans_pepper_pas_de_code():
    assert derive_verification_code("AA0042", "") == ""
    assert derive_verification_code("AA0042", "   ") == ""
    assert derive_verification_code("AA0042", None) == ""


def test_is_pepper_configured():
    assert is_pepper_configured(PEPPER) is True
    assert is_pepper_configured("") is False
    assert is_pepper_configured("   ") is False
    assert is_pepper_configured(None) is False


# --- Vérification -----------------------------------------------------------


def test_verify_code_correct():
    code = derive_verification_code("AA0042", PEPPER)
    assert verify_verification_code("AA0042", code, PEPPER) is True


def test_verify_code_saisie_tolerante():
    code = derive_verification_code("AA0042", PEPPER)
    # Minuscules + espaces internes/bord tolérés côté saisie.
    assert verify_verification_code("AA0042", code.lower(), PEPPER) is True
    assert verify_verification_code("AA0042", f"  {code[:3]} {code[3:]}  ", PEPPER) is True
    # Série elle aussi normalisée (casse/espaces).
    assert verify_verification_code("  aa0042 ", code, PEPPER) is True


def test_verify_code_faux():
    assert verify_verification_code("AA0042", "ZZZZZZ", PEPPER) is False


def test_verify_code_vide_ou_sans_pepper():
    code = derive_verification_code("AA0042", PEPPER)
    assert verify_verification_code("AA0042", "", PEPPER) is False
    assert verify_verification_code("AA0042", "   ", PEPPER) is False
    # Pepper absent → aucun code n'est valide, même une chaîne de 6 signes.
    assert verify_verification_code("AA0042", code, "") is False


def test_verify_code_mauvaise_serie():
    code = derive_verification_code("AA0042", PEPPER)
    # Le code d'une série ne vaut pas pour une autre.
    assert verify_verification_code("AA0043", code, PEPPER) is False


def test_normalize_verification_code():
    assert normalize_verification_code("  rj pk58 ") == "RJPK58"
    assert normalize_verification_code(None) == ""


@pytest.mark.parametrize("serial", ["AA0001", "ZZ9999", "PREF-000042", "x", ""])
def test_derivation_toujours_dans_alphabet(serial):
    code = derive_verification_code(serial, PEPPER)
    assert len(code) == 6
    assert all(c in VERIFICATION_CODE_ALPHABET for c in code)
