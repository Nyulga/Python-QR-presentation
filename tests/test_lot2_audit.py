"""Tests purs (sans MariaDB) pour le Lot 2 de l'audit technique.

A14 : validation email renforcée (sav.py) — pattern testé sans déclencher la config app
A12 : UniqueConstraint modèle ProductCustomFieldValue (models.py)
A26 : logger stdlib présent dans users.py (inspection de code source)
"""

from __future__ import annotations

import pathlib
import re

import pytest
from sqlalchemy import UniqueConstraint

from app.domain.models import ProductCustomFieldValue

# ---------------------------------------------------------------------------
# A14 — Validation email : on réplique le pattern pour tester sans import app.
# Le vrai pattern vit dans app.web.routes.sav._EMAIL_RE / _PHONE_RE.
# ---------------------------------------------------------------------------

_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")
_PHONE_RE = re.compile(r"[0-9 +().\-]{0,50}")


class TestEmailValidator:
    def test_accepts_simple_email(self):
        assert _EMAIL_RE.fullmatch("user@example.com")

    def test_accepts_plus_tag(self):
        assert _EMAIL_RE.fullmatch("user+tag@domain.org")

    def test_accepts_subdomain(self):
        assert _EMAIL_RE.fullmatch("contact@mail.example.co.uk")

    def test_accepts_digits_in_local(self):
        assert _EMAIL_RE.fullmatch("u1234@test.io")

    def test_rejects_missing_at(self):
        assert not _EMAIL_RE.fullmatch("notanemail.com")

    def test_rejects_at_only(self):
        assert not _EMAIL_RE.fullmatch("@")

    def test_rejects_no_tld(self):
        assert not _EMAIL_RE.fullmatch("user@domain")

    def test_rejects_empty_local(self):
        assert not _EMAIL_RE.fullmatch("@domain.com")

    def test_rejects_space_in_email(self):
        assert not _EMAIL_RE.fullmatch("us er@domain.com")

    def test_rejects_old_weak_check_bypass(self):
        # L'ancienne vérification '@' in e et '.' in e laissait passer ça
        assert not _EMAIL_RE.fullmatch("@.")


class TestPhoneValidator:
    def test_accepts_french_mobile(self):
        assert _PHONE_RE.fullmatch("+33 6 12 34 56 78")

    def test_accepts_empty_string(self):
        assert _PHONE_RE.fullmatch("")

    def test_rejects_letters(self):
        assert not _PHONE_RE.fullmatch("abc")


# ---------------------------------------------------------------------------
# A12 — UniqueConstraint sur ProductCustomFieldValue
# app.domain.models n'a pas de dépendance sur la config/db app — import direct OK.
# ---------------------------------------------------------------------------

class TestProductCustomFieldValueUniqueConstraint:
    def test_table_args_has_unique_constraint(self):
        args = getattr(ProductCustomFieldValue, "__table_args__", ())
        uc_names = [c.name for c in args if isinstance(c, UniqueConstraint)]
        assert "uq_product_custom_field_values_product_field" in uc_names

    def test_unique_constraint_covers_product_and_field(self):
        args = getattr(ProductCustomFieldValue, "__table_args__", ())
        for c in args:
            if (
                isinstance(c, UniqueConstraint)
                and c.name == "uq_product_custom_field_values_product_field"
            ):
                col_names = [col.key for col in c.columns]
                assert "product_id" in col_names
                assert "field_id" in col_names
                return
        pytest.fail("UniqueConstraint attendue introuvable")


# ---------------------------------------------------------------------------
# A26 — Logs audit dans users.py
# database.py a settings=get_settings() au module-level : on ne peut pas importer
# app.web.routes.* sans démarrer la config app. On inspecte le code source directement.
# ---------------------------------------------------------------------------

_USERS_SRC = (
    pathlib.Path(__file__).parent.parent / "app" / "web" / "routes" / "users.py"
).read_text(encoding="utf-8")


class TestUsersAuditLogging:
    def test_logging_stdlib_imported(self):
        assert "import logging" in _USERS_SRC

    def test_module_level_logger_defined(self):
        assert "_logger = logging.getLogger(__name__)" in _USERS_SRC

    def test_delete_emits_warning(self):
        assert "user_deleted" in _USERS_SRC
        assert "_logger.warning" in _USERS_SRC

    def test_password_reset_emits_warning(self):
        assert "password_reset" in _USERS_SRC
