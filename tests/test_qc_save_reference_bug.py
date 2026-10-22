"""Non-régression BUG-7 (recette prod 2026-07-10) : l'enregistrement d'un contrôle
qualité doit résoudre les règles PAR RÉFÉRENCE, comme l'affichage.

Avant correctif, ``enregistrer_controles_qualite`` appelait
``active_for_product_ids`` SANS ``reference_id`` → les règles scopées référence
étaient ignorées au save → « aucun contrôle configuré = OK » → un produit non
contrôlé (voire un « Non conforme » bloquant) ressortait « conforme » et passait
en fiche de fin de fabrication.

Le parcours d'enregistrement passe par un upsert MySQL
(``on_duplicate_key_update``) : ces tests tournent donc sur MariaDB réelle
(testcontainers, auto-skip si Docker absent), comme ``test_mobile_quality_save_mariadb``.
"""

from __future__ import annotations

import random

import pytest
from starlette.datastructures import FormData

from app.domain.constants import (
    MANUFACTURING_SHEET_STATUS,
    NON_CONFORMING_STATUS,
    QUALITY_IN_PROGRESS_STATUS,
)
from conftest import commercial_ref_id

# Enregistre les fixtures MariaDB (mariadb_engine) auprès de pytest.
pytest_plugins = ["conftest_mariadb"]


@pytest.fixture()
def qc_env(mariadb_engine):
    """Scope QC neuf et ISOLÉ (identifiants uniques) sur MariaDB : famille +
    sous-ensemble + référence + UNE règle bloquante scopée référence + un produit
    en contrôle qualité en cours."""
    from sqlalchemy.orm import sessionmaker

    from app.domain.models import Category, ProductFamily, Product, Reference, User
    from app.domain.repositories import QualityControlRuleRepository

    factory = sessionmaker(bind=mariadb_engine, autoflush=False, expire_on_commit=False)
    db = factory()
    tag = f"{random.randint(0, 999_999):06d}"
    serial = f"9{tag}"  # 7 chiffres, unique, stable après normalize_serial

    user = User(username=f"qc_{tag}", password_hash="x", role="admin")
    fam = ProductFamily(name=f"Fam {tag}")
    db.add_all([user, fam])
    db.flush()
    cat = Category(nom=f"SE {tag}", family_id=fam.id)
    db.add(cat)
    db.flush()
    ref = Reference(
        sous_ensemble_id=cat.id,
        family_id=fam.id,
        code=f"R{tag}",
        designation="Variante HF",
        commercial_reference_id=commercial_ref_id(db, f"R{tag}"),
        is_active=True,
        sort_order=1,
    )
    db.add(ref)
    db.flush()
    rules = QualityControlRuleRepository(db)
    # UNIQUE règle : BLOQUANTE, scopée RÉFÉRENCE (aucune règle de sous-ensemble).
    rules.add_rule(rules.reference_target_key(ref.id), "Ctrl HF", 1, user, is_blocking=True)
    db.add(
        Product(
            serial=serial,
            produit=cat.nom,
            sous_ensemble_id=cat.id,
            product_family_id=fam.id,
            reference_id=ref.id,
            statut=QUALITY_IN_PROGRESS_STATUS,
        )
    )
    db.commit()
    try:
        yield db, user, fam, cat, ref, rules, serial
    finally:
        db.close()


def _reference_rule_id(rules, cat, fam, ref):
    resolved = rules.active_for_product_ids(cat.id, fam.id, cat.nom, reference_id=ref.id)
    assert resolved, "la règle par référence doit être résolue quand reference_id est fourni"
    return resolved[0]["id"]


def _save_one(db, user, cat, serial, rid, value):
    from app.application.qualite.enregistrer_controles import enregistrer_controles_qualite

    form = FormData(
        [
            ("serial[]", serial),
            ("produit[]", str(cat.id)),
            ("produit_new[]", ""),
            ("quality_step[]", "1"),
            ("commentaire_qualite[]", ""),
            (f"quality_check_{serial}_{rid}", value),
        ]
    )
    return enregistrer_controles_qualite(db, user, form)


def _status(db, serial):
    from app.domain.repositories import ProductRepository

    product = ProductRepository(db).find_active_by_serial(serial)
    return product.statut if product else None


def test_blocking_ko_on_reference_rule_fails_product(qc_env):
    """« Non conforme » sur un contrôle BLOQUANT scopé référence => produit non conforme."""
    db, user, fam, cat, ref, rules, serial = qc_env
    rid = _reference_rule_id(rules, cat, fam, ref)
    _save_one(db, user, cat, serial, rid, "ko")
    assert _status(db, serial) == NON_CONFORMING_STATUS


def test_untouched_product_never_passes_ok(qc_env):
    """Produit AVEC règles configurées mais laissé « à contrôler » => jamais OK."""
    db, user, fam, cat, ref, rules, serial = qc_env
    rid = _reference_rule_id(rules, cat, fam, ref)
    _save_one(db, user, cat, serial, rid, "en_attente")
    assert _status(db, serial) != MANUFACTURING_SHEET_STATUS


def test_blocking_ok_on_reference_rule_passes_product(qc_env):
    """Cohérence : « Contrôle OK » sur l'unique contrôle bloquant => produit passe en fin de fab."""
    db, user, fam, cat, ref, rules, serial = qc_env
    rid = _reference_rule_id(rules, cat, fam, ref)
    _save_one(db, user, cat, serial, rid, "ok")
    assert _status(db, serial) == MANUFACTURING_SHEET_STATUS
