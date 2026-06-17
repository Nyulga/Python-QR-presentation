import pytest

from app.core.security import is_valid_serial_prefix
from app.domain.repositories import AbstractProductRepository
from app.domain.services import SerialService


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
