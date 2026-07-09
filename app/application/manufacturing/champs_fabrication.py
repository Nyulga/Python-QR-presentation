"""Champs de fabrication : lecture des valeurs soumises + ligne d'instantané.

Couche : application. Module métier : fin de fabrication.
Helpers partagés par les cas d'usage fin de fab. Comme pour la logistique, ces
fonctions reçoivent le formulaire soumis (``form``, mapping lecture seule façon
``FormData`` : ``.get``) — compromis assumé pour éviter de pré-extraire les
dizaines de clés dynamiques ``custom_field_<id>_<serial>``. Aucune écriture BD ici.
"""

from __future__ import annotations

from typing import Any


def _field_value(form: Any, field: dict[str, Any], base_name: str) -> str:
    if field.get("field_type") == "select" and field.get("options"):
        selected = str(form.get(f"{base_name}_select", "")).strip()
        if selected == "__manual__":
            selected = str(form.get(f"{base_name}_manual", "")).strip()
        return selected
    return str(form.get(base_name, "")).strip()


def custom_values_from_item(item: dict[str, Any], fields: list[dict[str, Any]]) -> dict[int, str]:
    """Valeurs des champs personnalisés d'un produit envoyées par l'API **mobile**.

    Contrairement à ``custom_values_for_product`` (formulaire web à clés plates), le
    mobile envoie un objet JSON par produit : ``item["custom_fields"]`` (dict indexé
    par id de champ) avec repli sur les clés ``custom_field_<id>`` de l'item. Fonction
    pure (aucune écriture) — extrait de l'ancien helper de présentation
    ``payload_fields._custom_values_from_item`` pour être utilisable côté cas d'usage.
    """
    payload = item.get("custom_fields")
    values: dict[int, str] = {}
    for field in fields:
        field_id = int(field["id"])
        value = ""
        if isinstance(payload, dict):
            value = str(payload.get(str(field_id), payload.get(field_id, ""))).strip()
        if not value:
            value = str(item.get(f"custom_field_{field_id}", "")).strip()
        values[field_id] = value
    return values


def custom_values_for_product(
    form: Any,
    fields: list[dict[str, Any]],
    serial: str,
    *,
    row_prefix: str = "custom_field",
    batch_prefix: str = "batch_custom_field",
) -> dict[int, str]:
    """Valeurs des champs personnalisés d'un produit : saisie par lot prioritaire,
    sinon valeur de la ligne (mêmes préfixes que le formulaire fin de fab)."""
    values: dict[int, str] = {}
    for field in fields:
        field_id = int(field["id"])
        batch_value = _field_value(form, field, f"{batch_prefix}_{field_id}")
        row_value = _field_value(form, field, f"{row_prefix}_{field_id}_{serial}")
        values[field_id] = batch_value or row_value
    return values


def sheet_entry(
    row: dict[str, Any],
    serial: str,
    date_fab: str,
    ordre_fabrication: str,
    field_ids: list[int],
    values: dict[int, str],
) -> dict[str, Any]:
    """Construit une ligne d'instantane pour la fiche persistee."""

    return {
        "serial": serial,
        "product_family": row.get("product_family") or "",
        "sous_ensemble": row.get("produit") or "",
        # Réf + Désignation figées dans l'instantané → colonnes obligatoires du PDF.
        "reference_code": row.get("reference_code") or "",
        "reference_designation": row.get("reference_designation") or "",
        "date_fab": date_fab,
        "ordre_fabrication": ordre_fabrication,
        "values": {str(fid): str(values.get(fid, "") or "") for fid in field_ids},
    }
