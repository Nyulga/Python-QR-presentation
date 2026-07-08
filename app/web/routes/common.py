"""Helpers partages par les routes HTML."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.core.auth import current_user
from app.core.dates import format_local_datetime
from app.core.security import (
    safe_redirect_target,
)
from app.core.templating import route_path
from app.domain.constants import (
    QUALITY_RESULT_LABELS,
    is_missing_article_choice,
)
from app.domain.models import User
from app.domain.repositories import (
    CategoryRepository,
    ProductFieldRepository,
    ProductRepository,
    QualityControlRepository,
    ReferenceRepository,
)
from app.domain.mirror_sync import MirrorSyncService
from app.domain.services import ProductCatalogService


def redirect_to(path: str, **params: object) -> RedirectResponse:
    return RedirectResponse(route_path(path, **params), status_code=303)


def is_live_fragment(request: Request) -> bool:
    """Vrai si la requête vient du module « sans refresh » (live-forms.js).

    Dans ce cas, une route renvoie le PARTIEL HTML à échanger dans le DOM au lieu
    d'une redirection. Sans cet en-tête (JS absent), le comportement historique
    (POST → redirect) est conservé — repli intégral, zéro fonctionnalité perdue.
    """
    return request.headers.get("X-Live-Fragment") == "1"


def attach_reference_labels(db: Session, rows: list[dict[str, Any]]) -> None:
    """Ajoute `reference_code` + `reference_designation` aux lignes produit (in place).

    Les lignes portent déjà `reference_id` (via `product_dict`) ; on résout le code
    + la désignation en un seul appel groupé, pour les colonnes « Réf » /
    « Désignation » des tableaux Produits et Contrôle qualité (v2.34.0).
    """
    ref_map = ReferenceRepository(db).codes_by_ids([row.get("reference_id") for row in rows])
    for row in rows:
        info = ref_map.get(row.get("reference_id")) or {}
        row["reference_code"] = info.get("code", "")
        row["reference_designation"] = info.get("designation", "")


def filter_int(value: object, default: int = 0) -> int:
    """Convertit un parametre de filtre en entier >= 0, tolerant au vide.

    Les selects HTML envoient une chaine vide pour l'option "Tous", ce qu'un
    parametre FastAPI type ``int`` refuse (erreur 422). On accepte donc une
    chaine et on convertit ici sans jamais lever d'exception, URL forgee comprise.
    """
    try:
        return max(0, int(str(value).strip() or default))
    except (TypeError, ValueError):
        return default


def require_web_user(request: Request, db: Session, roles: tuple[str, ...] | None = None) -> User | RedirectResponse:
    user = current_user(request, db)
    if not user:
        return redirect_to("/")
    if roles and user.role not in roles:
        raise HTTPException(status_code=403, detail="Acces refuse.")
    return user


def _remember_login_redirect(request: Request, target: str) -> None:
    request.session["login_redirect"] = safe_redirect_target(target, "/admin")
    request.session["login_error"] = "Connexion requise."


def _public_feature_requires_login(enabled: bool, require_authentication: bool) -> bool:
    return require_authentication or not enabled


def _selected_category(
    categories_repo: CategoryRepository,
    raw_value: object,
    new_value: str = "",
    family_id: int | None = None,
) -> tuple[str, int | None]:
    """Retourne le libelle affiche et l'id du sous-ensemble selectionne."""

    clean_value = str(raw_value or "").strip()
    clean_new = str(new_value or "").strip()
    if clean_value == "Creer un nouvel article" and not clean_new:
        return "", None
    if clean_value == "Creer un nouvel article" and clean_new:
        categories_repo.add(clean_new, family_id)
        category = categories_repo.category_by_name(clean_new)
        return clean_new, int(category["id"]) if category else None
    category_id = ProductCatalogService._to_int(clean_value)
    category = categories_repo.resolve_category(category_id, clean_value)
    if category:
        return str(category["nom"]), int(category["id"])
    return clean_value, None


def _public_preview_value(value: Any, fallback: str = "") -> str:
    if value is None or value == "":
        return fallback
    return format_local_datetime(value)


def _public_sheet_preview_rows(
    db: Session,
    selected_fields: list[str],
    selected_custom_field_ids: list[int],
    product_family_id: int = 0,
) -> list[dict[str, Any]]:
    """Construit un apercu sans injecter de HTML ni de champs libres utilisateur."""

    products = ProductRepository(db)
    field_repo = ProductFieldRepository(db)
    sample_product = None
    first_row = products.active_list(limit=1, product_family_id=product_family_id)
    if first_row:
        sample_product = products.detail_by_serial(str(first_row[0]["serial"]))
    quality = (
        QualityControlRepository(db).find_by_serial(str(sample_product["serial"]))
        if sample_product
        else None
    )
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
    selected_set = set(selected_fields)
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

    selected_custom_set = {int(value) for value in selected_custom_field_ids}
    for field in field_repo.active_fields():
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
    return rows


def resolve_rules_family_context(
    categories_repo: CategoryRepository,
    raw_family_id: object,
    references_repo: ReferenceRepository | None = None,
) -> dict:
    """Contexte de famille partagé par les 4 pages Règles.

    Sélectionne la première famille si l'ID est absent ou invalide. Si
    ``references_repo`` est fourni, ajoute ``references_by_category`` (les
    références de chaque sous-ensemble, archivées comprises) pour le référentiel.
    """
    families = categories_repo.family_rows()
    fid = filter_int(raw_family_id)
    family_ids = {int(f["id"]) for f in families}
    if fid not in family_ids:
        # Défaut : 1re vraie famille, en évitant le placeholder « Article non créé ».
        default = next(
            (f for f in families if not is_missing_article_choice(f["name"])),
            families[0] if families else None,
        )
        fid = int(default["id"]) if default else 0
    selected = next((f for f in families if int(f["id"]) == fid), None)
    subsets_by_family: dict[int, list] = {}
    for cat in categories_repo.category_payload():
        if cat.get("family_id"):
            fam_id = int(cat["family_id"])
            subsets_by_family.setdefault(fam_id, []).append(cat)
    references_by_category = (
        references_repo.by_category_map(include_inactive=True) if references_repo else {}
    )
    return {
        "rules_families": families,
        "rules_selected_family_id": fid,
        "rules_selected_family": selected,
        "rules_subsets_by_family": subsets_by_family,
        "references_by_category": references_by_category,
    }
