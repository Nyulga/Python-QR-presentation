from app.core.security import is_valid_serial, safe_csv_cell, validate_password_strength


def test_safe_csv_cell_neutralizes_excel_prefixes():
    assert safe_csv_cell("=cmd") == "'=cmd"
    assert safe_csv_cell("+test") == "'+test"
    assert safe_csv_cell("-test") == "'-test"
    assert safe_csv_cell("@test") == "'@test"
    assert safe_csv_cell("\tformula") == "'\tformula"


def test_safe_csv_cell_keeps_normal_values():
    assert safe_csv_cell("AA 0057") == "AA 0057"


def test_serial_validation_accepts_expected_format():
    assert is_valid_serial("AA 0057")
    assert is_valid_serial("GLA-A0001")
    assert not is_valid_serial("")
    assert not is_valid_serial("../SECRET")


def test_password_strength_requires_mixed_secret():
    assert validate_password_strength("weak")
    assert validate_password_strength("Apsys-Strong-2026!") == []
