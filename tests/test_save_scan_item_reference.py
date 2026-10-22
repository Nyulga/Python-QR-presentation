"""Alignement mobile ↔ Python : ``save_scan_item`` persiste ``reference_id``.

Demande d'intégration back-end (branche mobile ``feat/alignement-mobile-python``,
v1.1.0) : l'affectation de lot mobile (``POST /api/mobile/scan/save``) envoie un
``reference_id`` par article. Il était ignoré au save → le produit restait sans
référence → le QC ne pouvait pas résoudre les règles propres à la référence.

Le save de lot passe par un upsert MySQL (``on_duplicate_key_update``) → test sur
MariaDB réelle (testcontainers, auto-skip si Docker absent).
"""

from __future__ import annotations

import random
from conftest import commercial_ref_id

pytest_plugins = ["conftest_mariadb"]


def test_save_scan_item_persists_reference_id_and_qc_rules_resolve(mariadb_engine):
    from sqlalchemy.orm import sessionmaker

    from app.domain.constants import (
        QUALITY_IN_PROGRESS_STATUS,
        UNASSIGNED_PRODUCT,
        UNASSIGNED_STATUS,
    )
    from app.domain.models import Category, ProductFamily, Product, Reference, User
    from app.domain.repositories import (
        CategoryRepository,
        ProductLogger,
        ProductRepository,
        QualityControlRuleRepository,
    )
    from app.domain.services import ProductImportService

    db = sessionmaker(bind=mariadb_engine, autoflush=False, expire_on_commit=False)()
    try:
        tag = f"{random.randint(0, 999_999):06d}"
        serial = f"7{tag}"  # 7 chiffres, valide

        user = User(username=f"scan_{tag}", password_hash="x", role="admin")
        fam = ProductFamily(name=f"Fam {tag}")
        db.add_all([user, fam])
        db.flush()
        cat = Category(nom=f"SE {tag}", family_id=fam.id)
        db.add(cat)
        db.flush()
        ref = Reference(
            sous_ensemble_id=cat.id, family_id=fam.id, code=f"R{tag}",
            designation="Variante HF", is_active=True, sort_order=1,
            commercial_reference_id=commercial_ref_id(db, f"R{tag}"),
        )
        db.add(ref)
        db.flush()
        # Règle QC BLOQUANTE scopée RÉFÉRENCE.
        rules_repo = QualityControlRuleRepository(db)
        rules_repo.add_rule(rules_repo.reference_target_key(ref.id), "Ctrl HF", 1, user, is_blocking=True)
        # Numéro généré, non affecté.
        db.add(Product(serial=serial, produit=UNASSIGNED_PRODUCT, statut=UNASSIGNED_STATUS))
        db.commit()

        service = ProductImportService(
            ProductRepository(db), CategoryRepository(db), ProductLogger(db),
            # 1.42.0 : « agit en administrateur des produits » est désormais un
            # drapeau explicite (permission ``produits.creer``, résolue par
            # l'appelant) et non plus une déduction du nom de rôle. L'utilisateur
            # du scénario est admin → comportement inchangé.
            can_create_products=True,
        )
        result = service.save_scan_item(
            {
                "serial": serial,
                "sous_ensemble_id": cat.id,
                "reference_id": ref.id,
                "statut": QUALITY_IN_PROGRESS_STATUS,
            },
            user,
            create_action="assigned",
        )
        db.commit()

        assert result["status"] == "saved", result
        assert result["product"]["reference_id"] == ref.id  # dans la réponse

        product = ProductRepository(db).find_active_by_serial(serial)
        assert product.reference_id == ref.id  # persisté en base

        # Chaîne QC-par-réf : la règle scopée référence est maintenant résolue pour ce produit.
        resolved = QualityControlRuleRepository(db).active_for_product_ids(
            product.sous_ensemble_id, product.product_family_id, product.produit,
            reference_id=product.reference_id,
        )
        assert "Ctrl HF" in [r["label"] for r in resolved]
    finally:
        db.close()
