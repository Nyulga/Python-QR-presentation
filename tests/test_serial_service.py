import pytest

from app.core.security import is_valid_serial_prefix
from app.domain.repositories import AbstractProductRepository
from app.domain.services import SerialService
from app.domain.services.serial_service import MAX_SERIAL_LENGTH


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
