import pytest

from app.core.security import is_valid_serial_prefix
from app.domain.repositories import AbstractProductRepository
from app.domain.services import SerialService
from app.domain.services.serial_service import (
    DEFAULT_SERIAL_PREFIX,
    DEFAULT_SERIAL_WIDTH,
    LEGACY_SERIAL_FLOORS,
    MAX_SERIAL_LENGTH,
    legacy_floor_error,
)


class FakeProductRepository(AbstractProductRepository):
    """Double de test en memoire : aucune base de donnees requise (DIP)."""

    def __init__(self, serials=None):
        self.serials = serials or []
        self.saved = []

    def serials_by_prefix(self, prefix):
        return [serial for serial in self.serials if serial.startswith(prefix)]

    def find_active_by_serial(self, serial):
        return None

    def find_any_by_serial(self, serial):
        return None

    def upsert_admin(self, data):
        self.saved.append(("admin", data))

    def upsert_operator(self, data):
        self.saved.append(("operator", data))


def test_build_range_preserves_five_digit_start():
    service = SerialService(FakeProductRepository())

    assert service.build_range("GLA", "", "00001", 3) == [
        "GLA00001",
        "GLA00002",
        "GLA00003",
    ]


def test_build_range_preserves_six_digit_start():
    service = SerialService(FakeProductRepository())

    assert service.build_range("GLA", "", "000014", 2) == [
        "GLA000014",
        "GLA000015",
    ]


def test_build_range_allows_alphanumeric_start_before_numeric_suffix():
    service = SerialService(FakeProductRepository())

    assert service.build_range("GLA", "-", "A0009", 3) == [
        "GLA-A0009",
        "GLA-A0010",
        "GLA-A0011",
    ]


def test_build_range_rejects_start_without_numeric_suffix():
    service = SerialService(FakeProductRepository())

    with pytest.raises(ValueError):
        service.build_range("GLA", "", "ABC", 1)


def test_next_parts_uses_same_numeric_width_and_static_start():
    service = SerialService(FakeProductRepository(["GLA-A0009", "GLA-A0010"]))

    assert service.next_parts("GLA", "-", 4, start_static="A") == {
        "number": 11,
        "width": 4,
        "raw": "A0011",
        "preview": "GLA-A0011",
        "start_static": "A",
    }


def test_serial_prefix_has_no_arbitrary_length_limit():
    assert is_valid_serial_prefix("GLA123" * 20)


def test_next_parts_simple_sequential_without_prefix_starts_at_one():
    """Sans prefixe, la generation demarre a 0000001 en ignorant les seriaux prefixes."""
    service = SerialService(FakeProductRepository(["AA0001", "AA0002"]))

    result = service.next_parts("", "", preferred_width=7)

    assert result["raw"] == "0000001"
    assert result["preview"] == "0000001"


def test_next_parts_simple_sequential_increments_existing_numeric():
    """Seuls les seriaux purement numeriques de meme largeur comptent pour le prochain."""
    service = SerialService(
        FakeProductRepository(["0000001", "0000002", "AA0009"])
    )

    result = service.next_parts("", "", preferred_width=7)

    assert result["raw"] == "0000003"


def test_build_range_simple_sequential_without_prefix():
    service = SerialService(FakeProductRepository())

    assert service.build_range("", "", "0000001", 3) == [
        "0000001",
        "0000002",
        "0000003",
    ]


# --------------------------------------------------------------------------- #
# Plafond de generation (lot R2) : serie <= 10 caracteres                      #
# --------------------------------------------------------------------------- #
def test_max_serial_length_is_ten():
    assert MAX_SERIAL_LENGTH == 10
    assert SerialService.MAX_SERIAL_LENGTH == 10


@pytest.mark.parametrize(
    ("prefix", "separator", "attendu"),
    [
        ("", "", 10),
        ("AA", "", 8),
        ("PRE", "", 7),  # prefixe 3 -> 7 chiffres (regle PO)
        ("PREF", "", 6),  # prefixe 4 -> 6 chiffres
        ("GLA", "-", 6),  # le separateur compte aussi
        ("PREFIXE99", "-", 0),  # 9 + 1 : plus aucune place
        ("PREFIXETROPLONG", "", -5),  # negatif : refus a l'appelant
    ],
)
def test_available_number_width_shrinks_with_the_prefix(prefix, separator, attendu):
    assert SerialService.available_number_width(prefix, separator) == attendu


def test_next_parts_reduces_default_width_under_the_cap():
    """La largeur par defaut se reduit toute seule selon le prefixe."""
    service = SerialService(FakeProductRepository())

    # Prefixe 3 -> 7 chiffres (largeur preferee conservee).
    assert service.next_parts("PRE", "", preferred_width=7)["raw"] == "0000001"
    # Prefixe 4 -> 6 chiffres.
    assert service.next_parts("PREF", "", preferred_width=7)["raw"] == "000001"
    # Sans prefixe, comportement actuel inchange.
    assert service.next_parts("", "", preferred_width=7)["raw"] == "0000001"
    # Le total reste sous le plafond dans les trois cas.
    for prefix in ("PRE", "PREF", ""):
        raw = service.next_parts(prefix, "", preferred_width=7)["raw"]
        assert len(prefix) + len(raw) <= MAX_SERIAL_LENGTH


def test_range_exceeds_max_length_checks_the_whole_range():
    """Le controle porte sur la serie la PLUS LONGUE de la plage, pas la 1re."""
    # 10 caracteres pile : accepte.
    assert not SerialService.range_exceeds_max_length("PREF", "", "000001", 5)
    # 11 caracteres des le depart : refuse.
    assert SerialService.range_exceeds_max_length("PREF", "", "0000001", 1)
    # Depart a 10 caracteres mais la plage FRANCHIT le plafond en cours de route
    # (999999 -> 1000000 = 7 chiffres avec un prefixe de 4).
    assert not SerialService.range_exceeds_max_length("PREF", "", "999999", 1)
    assert SerialService.range_exceeds_max_length("PREF", "", "999999", 2)
    # Le separateur et la partie statique du depart comptent.
    assert SerialService.range_exceeds_max_length("GLA", "-", "A000001", 1)
    assert not SerialService.range_exceeds_max_length("GLA", "-", "A00001", 1)


def test_range_exceeds_max_length_rejects_invalid_start():
    with pytest.raises(ValueError):
        SerialService.range_exceeds_max_length("GLA", "", "ABC", 1)


# --------------------------------------------------------------------------- #
# Prefixe par defaut IN- et planchers du parc historique                       #
# --------------------------------------------------------------------------- #
def test_default_prefix_is_disjoint_from_the_legacy_shapes():
    """L'invariant qui fonde le choix de ``IN-`` : lettre initiale + tiret.

    Le parc historique n'a que deux formes — lettre(s)+chiffres SANS tiret, et
    chiffres+tiret+chiffres. Une serie a initiale alphabetique CONTENANT un tiret
    n'appartient donc a aucune des deux, et le restera quelle que soit la
    croissance des compteurs Excel.
    """
    assert DEFAULT_SERIAL_PREFIX[0].isalpha()
    assert "-" in DEFAULT_SERIAL_PREFIX
    # Aucun prefixe historique ne combine les deux.
    for prefix in LEGACY_SERIAL_FLOORS:
        assert not (prefix[0].isalpha() and "-" in prefix), prefix


def test_default_prefix_generates_six_digits_and_stays_under_the_cap():
    """``IN-000001`` : 9 caracteres, un cran sous le plafond de 10."""
    service = SerialService(FakeProductRepository())

    result = service.next_parts(DEFAULT_SERIAL_PREFIX, "", preferred_width=7)

    assert result["preview"] == "IN-000001"
    assert result["width"] == DEFAULT_SERIAL_WIDTH == 6
    assert len(result["preview"]) == 9 < MAX_SERIAL_LENGTH


def test_default_prefix_keeps_a_single_width_across_generations():
    """Regression : la largeur preferee de 7 ne doit PAS reprendre la main.

    Sans le schema impose, ``available_number_width("IN-") = 7`` l'emporterait et
    la suite de ``IN-000012`` serait ``IN-0000001`` — un second format sous le
    meme prefixe, que le calcul du prochain numero ne sait pas rapprocher.
    """
    service = SerialService(FakeProductRepository(["IN-000011", "IN-000012"]))

    assert service.next_parts(DEFAULT_SERIAL_PREFIX, "", preferred_width=7)["preview"] == (
        "IN-000013"
    )


@pytest.mark.parametrize(
    ("prefix", "attendu"),
    [
        ("A", "A900001"),  # 1 lettre + 6 chiffres, bloc 9 reserve a l'app
        ("Z", "Z900001"),
        ("AA", "AA90001"),  # Muza, 5 chiffres
        ("PE", "PE9001"),  # EVE plateau, 4 chiffres
        ("030-", "030-9001"),  # EVE base, 4 chiffres
    ],
)
def test_legacy_prefixes_start_in_the_reserved_high_block(prefix, attendu):
    """Sur un prefixe du parc historique, la generation demarre au plancher."""
    service = SerialService(FakeProductRepository())

    result = service.next_parts(prefix, "", preferred_width=7)

    assert result["preview"] == attendu
    assert len(attendu) <= MAX_SERIAL_LENGTH


def test_legacy_prefix_continues_above_the_floor_once_used():
    """Le plancher est un DEPART, pas un blocage : la suite s'enchaine."""
    service = SerialService(FakeProductRepository(["A900001", "A900002"]))

    assert service.next_parts("A", "", preferred_width=7)["preview"] == "A900003"


def test_legacy_prefix_ignores_imported_historical_serials():
    """Une fois le parc importe, il ne fait pas redescendre le compteur."""
    service = SerialService(FakeProductRepository(["A000001", "A006532", "A900001"]))

    # Le maximum a 6 chiffres est 900001 (et non 6532) : la suite reste dans le
    # bloc reserve, sans jamais empieter sur les numeros historiques.
    assert service.next_parts("A", "", preferred_width=7)["preview"] == "A900002"


def test_unknown_prefix_keeps_the_historical_behaviour():
    """Un prefixe hors table garde la largeur preferee de l'appelant."""
    service = SerialService(FakeProductRepository())

    assert service.next_parts("GLA", "", preferred_width=7)["preview"] == "GLA0000001"
    assert service.next_parts("", "", preferred_width=7)["preview"] == "0000001"


@pytest.mark.parametrize(
    ("prefix", "start", "attendu"),
    [
        ("A", "000001", 900_001),  # plein dans le parc historique
        ("A", "006533", 900_001),  # juste apres le dernier numero connu
        ("A", "899999", 900_001),  # sous le plancher
        ("A", "900001", None),  # pile au plancher : accepte
        ("A", "900500", None),
        ("AA", "00423", 90_001),
        ("PE", "0021", 9_001),
        ("030-", "2407", 9_001),
        ("AB", "000001", None),  # prefixe libre : aucun plancher
        ("IN-", "000001", None),  # prefixe par defaut : aucun plancher
        ("A", "X000001", None),  # partie statique : hors plan d'allocation
        ("A", "ABC", None),  # depart invalide : refuse ailleurs
    ],
)
def test_start_below_legacy_floor(prefix, start, attendu):
    assert SerialService.start_below_legacy_floor(prefix, start) == attendu


def test_legacy_floor_error_names_the_first_allowed_serial():
    message = legacy_floor_error("A")

    assert "A900001" in message


def test_every_letter_of_the_alphabet_is_covered():
    """Les 26 lettres sont servies dans le parc historique : aucune n'est libre."""
    import string

    for letter in string.ascii_uppercase:
        assert letter in LEGACY_SERIAL_FLOORS
