"""Cas d'usage : traçage (audit) des exports de numéros de série.

Couche : application. Module métier : numéros de série.
Le rendu du fichier (XLS / PDF d'étiquettes) reste en présentation (route) ; ici
on ne porte que la trace d'audit de l'export et sa transaction.

Effets de bord : ligne de journal + commit.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.domain.repositories import ProductLogger


def tracer_export_serials(db: Session, user, generation, rows_count: int) -> None:  # type: ignore[no-untyped-def]
    """Journalise l'export XLS d'une génération de numéros de série, puis commit."""
    ProductLogger(db).log(
        user,
        generation.first_serial or f"generation-{generation.id}",
        "serials_exported",
        None,
        {"generation_id": generation.id, "rows": rows_count},
    )
    db.commit()


def tracer_export_etiquettes_serials(
    db: Session, user, generation, rows_count: int, product_name: str
) -> None:  # type: ignore[no-untyped-def]
    """Journalise l'export PDF des étiquettes (Avery L6008) d'une génération, puis commit."""
    ProductLogger(db).log(
        user,
        generation.first_serial or f"generation-{generation.id}",
        "serials_labels_exported",
        None,
        {
            "generation_id": generation.id,
            "rows": rows_count,
            "format": "Avery L6008",
            "produit": str(product_name or "")[:50],
        },
    )
    db.commit()
