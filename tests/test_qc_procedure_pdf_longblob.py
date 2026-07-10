"""Non-régression BUG-4 (recette prod 2026-07-10) : le PDF de procédure QC doit
pouvoir dépasser 64 Ko.

La colonne ``quality_control_rules.procedure_pdf`` était un ``BLOB`` (64 Ko max) :
tout PDF réel échouait avec ``1406 Data too long``. Passée en ``LONGBLOB``, un PDF
de plus de 64 Ko s'enregistre et se relit. Ne peut se vérifier que sur MariaDB
(SQLite n'a pas de limite BLOB) — auto-skip si Docker absent.
"""

from __future__ import annotations

import random


pytest_plugins = ["conftest_mariadb"]

# ~100 Ko : au-delà de la limite BLOB (64 Ko), en-tête PDF valide (magic bytes).
_BIG_PDF = b"%PDF-1.4\n" + b"0" * (100 * 1024)


def test_procedure_pdf_over_64kb_is_stored_and_read_back(mariadb_engine):
    from sqlalchemy.orm import sessionmaker

    from app.domain.models import Category, ProductFamily, User
    from app.domain.repositories import QualityControlRuleRepository

    db = sessionmaker(bind=mariadb_engine, autoflush=False, expire_on_commit=False)()
    try:
        tag = f"{random.randint(0, 999_999):06d}"
        user = User(username=f"qc_{tag}", password_hash="x", role="admin")
        fam = ProductFamily(name=f"Fam {tag}")
        db.add_all([user, fam])
        db.flush()
        cat = Category(nom=f"SE {tag}", family_id=fam.id)
        db.add(cat)
        db.flush()
        rules = QualityControlRuleRepository(db)
        rule = rules.add_rule(rules.subset_target_key(cat.id), f"Ctrl {tag}", 1, user)
        db.flush()

        ok, message = rules.set_procedure_pdf(rule.id, "procedure.pdf", _BIG_PDF)
        assert ok, message
        db.commit()  # sans le fix LONGBLOB : pymysql.err.DataError 1406 ici

        stored = rules.get_procedure_pdf(rule.id)
        assert stored is not None
        assert stored["content"] == _BIG_PDF
        assert len(stored["content"]) > 64 * 1024
    finally:
        db.close()
