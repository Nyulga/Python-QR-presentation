"""Aperçu de la fiche publique (gouvernance de publication PAR RÉFÉRENCE).

Couche : présentation. Construit un aperçu des lignes de la fiche publique à partir
d'un produit échantillon, sans injecter de HTML ni de champ libre utilisateur.
Utilisé par la page de réglages du miroir public. Extrait de l'ancien ``common.py``
(nom vague, §14).

Lot P2 (§20) : l'aperçu consomme le MÊME résolveur que la synchro réelle —
``MirrorSyncService.sheet_publication_plan`` sur la politique ``product_sheet``
de la référence COMMERCIALE du produit échantillon (v1.2.0 : produit → article
→ commerciale), puis ``resolve_sections`` pour la plaque. Jamais une copie des
règles : ce module ne fait que présenter le plan. La config globale
(``fields``/``publish_*`` de ``public_product_sheet_settings``) ne fait plus
autorité pour les produits ; son écran reste en place (lot P5).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.dates import format_local_datetime
from app.domain.constants import QUALITY_RESULT_LABELS
from app.domain.mirror_sync import MirrorSyncService
from app.domain.repositories import (
    DEFAULT_REFERENCE_PUBLICATION,
    ClientRepository,
    CommercialReferencePublicationRepository,
    CommercialReferenceRepository,
    NameplateRepository,
    ProductFieldRepository,
    ProductRepository,
    QualityControlRepository,
)
from app.domain.repositories.reference_publication import SURFACE_PRODUCT_SHEET


def _public_preview_value(value: Any, fallback: str = "") -> str:
    if value is None or value == "":
        return fallback
    return format_local_datetime(value)


def _public_sheet_preview_rows(
    db: Session,
    product_family_id: int = 0,
) -> list[dict[str, Any]]:
    """Construit un apercu sans injecter de HTML ni de champs libres utilisateur.

    « Vraiment représentatif de la sortie » : les lignes marquées ``selected``
    sont EXACTEMENT celles que la synchro publierait pour le produit échantillon
    — champs produit, champs personnalisés (``custom:<id>`` applicables à sa
    référence), Référence + Désignation, plaque signalétique résolue et
    contrainte, mention du contact SAV — selon le plan de la politique
    ``product_sheet`` de SA référence (même résolveur que ``mirror_sync``, §20).
    Sans référence (ou sans produit), l'aperçu montre le jeu minimal sûr /
    défaut §17 (``DEFAULT_REFERENCE_PUBLICATION``) sans journaliser d'événement
    système : l'aperçu est une lecture d'écran, pas une publication (§18 reste
    porté par la synchro réelle).
    """

    products = ProductRepository(db)
    sample_product = None
    first_row = products.active_list(limit=1, product_family_id=product_family_id)
    if first_row:
        sample_product = products.detail_by_serial(str(first_row[0]["serial"]))
    quality = (
        QualityControlRepository(db).find_by_serial(str(sample_product["serial"]))
        if sample_product
        else None
    )
    reference_id = int(sample_product.get("reference_id") or 0) if sample_product else 0
    # v1.2.0 : la politique, l'identité publiée et les specs de plaque viennent
    # de la référence COMMERCIALE liée à l'article du produit échantillon.
    commercial = (
        CommercialReferenceRepository(db).by_article_reference_id(reference_id)
        if reference_id
        else None
    )
    if commercial is not None:
        policy_keys = (
            CommercialReferencePublicationRepository(db)
            .policy(int(commercial["id"]))
            .get(SURFACE_PRODUCT_SHEET, [])
        )
    else:
        policy_keys = list(DEFAULT_REFERENCE_PUBLICATION[SURFACE_PRODUCT_SHEET])
    plan = MirrorSyncService.sheet_publication_plan(policy_keys)
    selected_set = set(plan["fields"])
    selected_custom_set = set(plan["custom_ids"])

    field_repo = ProductFieldRepository(db)
    custom_values = field_repo.values_for_product(int(sample_product["id"])) if sample_product else {}
    quality_progress = ""
    if quality:
        quality_progress = (
            f"{int(quality.get('completed_steps') or 0)} / "
            f"{int(quality.get('total_steps') or 0)} etape(s)"
        )
    fixed_values = {
        "serial": sample_product.get("serial") if sample_product else "",
        "product_family": sample_product.get("product_family") if sample_product else "",
        "sous_ensemble": sample_product.get("produit") if sample_product else "",
        "statut": sample_product.get("statut") if sample_product else "",
        "client": sample_product.get("client") if sample_product else "",
        "date_fab": sample_product.get("date_fab") if sample_product else "",
        "commentaire": sample_product.get("commentaire") if sample_product else "",
        "created_at": sample_product.get("created_at") if sample_product else "",
        "updated_at": sample_product.get("updated_at") if sample_product else "",
        "quality_resultat": QUALITY_RESULT_LABELS.get(str(quality.get("resultat") or ""), "") if quality else "",
        "quality_progress": quality_progress,
        "quality_updated_at": quality.get("updated_at") if quality else "",
    }

    rows: list[dict[str, Any]] = []
    for key, meta in MirrorSyncService.PUBLIC_FIELDS.items():
        rows.append(
            {
                "key": key,
                "label": meta["label"],
                "value": _public_preview_value(fixed_values.get(key), str(meta.get("sample") or "")),
                "source": meta["source"],
                "selected": key in selected_set,
                "sensitive": bool(meta.get("sensitive")),
                "required": bool(meta.get("required")),
            }
        )

    # Champs personnalisés APPLICABLES au produit échantillon (global +
    # sous-ensemble parent + référence — même résolution que la validation P1
    # et que la revalidation de la synchro).
    for field in field_repo.active_fields(
        category_id=sample_product.get("sous_ensemble_id") if sample_product else None,
        reference_id=reference_id or None,
    ):
        field_id = int(field["id"])
        rows.append(
            {
                "key": f"custom_{field_id}",
                "label": field["label"],
                "value": _public_preview_value(
                    custom_values.get(field_id),
                    (field["options"][0] if field.get("options") else "Valeur exemple"),
                ),
                "source": f"product_custom_field_values.field_id={field_id}",
                "selected": field_id in selected_custom_set,
                "sensitive": False,
                "required": False,
            }
        )

    # Référence + Désignation : identité de la COMMERCIALE (v1.2.0), gouvernée
    # par LEURS clés dans la politique de la commerciale (mêmes règles que la
    # synchro réelle — le produit doit porter une référence).
    if sample_product and commercial is not None:
        ref_code = str(commercial.get("code") or "").strip()
        ref_designation = str(commercial.get("designation") or "").strip()
        if plan["publish_reference_code"] and ref_code:
            rows.append(
                {
                    "key": "reference_code",
                    "label": "Référence",
                    "value": ref_code,
                    "source": "commercial_references.code",
                    "selected": True,
                    "sensitive": False,
                    "required": False,
                }
            )
        if plan["publish_reference_designation"] and ref_designation:
            rows.append(
                {
                    "key": "reference_designation",
                    "label": "Désignation",
                    "value": ref_designation,
                    "source": "commercial_references.designation",
                    "selected": True,
                    "sensitive": False,
                    "required": False,
                }
            )

    # Plaque signalétique résolue, CONTRAINTE au plan de la référence comme sur
    # le chemin miroir (lignes ``field`` par les champs publiés, lignes
    # ``specs`` par le pseudo-champ ``nameplate_specs``) — représentative de ce
    # que la synchro publierait réellement pour ce produit échantillon.
    if sample_product:
        nameplate_repo = NameplateRepository(db)
        nameplate_template = nameplate_repo.template()
        if nameplate_template["enabled"]:
            product_values = {
                "serial": sample_product.get("serial"),
                "product_family": sample_product.get("product_family"),
                "sous_ensemble": sample_product.get("produit"),
                # v1.2.0 : la plaque publique affiche l'identité COMMERCIALE.
                "reference_code": (commercial or {}).get("code"),
                "reference_designation": (commercial or {}).get("designation"),
                "statut": sample_product.get("statut"),
                "date_fab": sample_product.get("date_fab"),
                "client": sample_product.get("client"),
            }
            reference_specs = nameplate_repo.specs_for_commercial_reference(
                (commercial or {}).get("id")
            )
            resolved_sections = NameplateRepository.resolve_sections(
                nameplate_template["sections"],
                product_values,
                reference_specs,
                allowed_fields=plan["nameplate_allowed"],
            )
            for section in resolved_sections:
                for row in section["rows"]:
                    rows.append(
                        {
                            "key": "_nameplate",
                            "label": f"Plaque · {row['label']}" if row["label"] else "Plaque",
                            "value": row["value"],
                            "source": "nameplate_template",
                            "selected": True,
                            "sensitive": False,
                            "required": False,
                        }
                    )

    # Contact SAV : même index que la synchro réelle (client ACTIF avec un
    # distributeur configuré) — ``sav_contact`` absent de la politique de la
    # référence ⇒ rien n'est ajouté (représentatif de R4, le retrait réel, pas
    # un simple masquage à l'affichage).
    if plan["publish_sav_contact"] and sample_product:
        client_sav = ClientRepository(db).sav_index().get(
            ClientRepository.normalize(sample_product.get("client") or "")
        )
        if client_sav is not None:
            rows.append(
                {
                    "key": "_sav_email",
                    "label": "Contact SAV",
                    "value": f"{client_sav.email_sav} ({client_sav.nom})",
                    "source": "clients.email_sav",
                    "selected": True,
                    "sensitive": False,
                    "required": False,
                }
            )

    return rows
