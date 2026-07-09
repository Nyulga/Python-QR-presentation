"""Repo : plaque signalétique publique (#6).

Deux portées :
- **Identité fabricant GLOBALE** (Fabricant, Adresse, Téléphone, Contact,
  « Made in France », activation) → stockée en JSON dans ``app_settings``
  (clé ``nameplate_identity``). Commune à tous les produits.
- **Specs « Conformité » PAR RÉFÉRENCE** (libellé + valeur, ordonnées) →
  table ``reference_nameplate_specs``.

La transaction (commit) est portée par la couche application appelante.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.domain.models import AppSetting, ReferenceNameplateSpec

_IDENTITY_KEY = "nameplate_identity"


class NameplateRepository:
    """Accès aux données de la plaque signalétique (identité globale + specs réf)."""

    def __init__(self, db: Session) -> None:
        self.db = db

    # ── Identité fabricant (globale, app_settings) ──────────────────────────
    # Bloc « Identité » de la plaque = liste de champs LIBRES (libellé + valeur),
    # entièrement personnalisables (ajout / renommage / suppression) depuis
    # Réglages > Fiche publique. + interrupteurs `enabled` (afficher la plaque)
    # et `made_in_france` (bandeau « Conçu & fabriqué en France »).
    def identity(self) -> dict[str, Any]:
        """Identité fabricant globale : ``{enabled, made_in_france, fields:[{label,value}]}``."""
        row = self.db.scalar(select(AppSetting).where(AppSetting.setting_key == _IDENTITY_KEY))
        data: dict[str, Any] = {}
        if row and row.setting_value:
            try:
                loaded = json.loads(row.setting_value)
                if isinstance(loaded, dict):
                    data = loaded
            except (ValueError, TypeError):
                data = {}
        fields: list[dict[str, str]] = []
        raw_fields = data.get("fields")
        if isinstance(raw_fields, list):
            for item in raw_fields:
                if isinstance(item, dict) and str(item.get("label") or "").strip():
                    fields.append(
                        {"label": str(item["label"]).strip(), "value": str(item.get("value") or "")}
                    )
        elif not raw_fields:
            # Rétro-compat : ancien format à champs fixes → converti en lignes libres.
            for label, key in (
                ("Fabricant", "manufacturer"),
                ("Adresse", "address"),
                ("Téléphone", "phone"),
                ("Contact", "contact"),
            ):
                value = str(data.get(key) or "").strip()
                if value:
                    fields.append({"label": label, "value": value})
        return {
            "enabled": bool(data.get("enabled", False)),
            "made_in_france": bool(data.get("made_in_france", True)),
            "fields": fields,
        }

    def set_identity(self, values: dict[str, Any], user: Any) -> None:
        """Enregistre l'identité fabricant globale (sans commit).

        ``values`` : ``{enabled, made_in_france, fields:[{label,value}]}``. Les
        lignes sans libellé sont ignorées.
        """
        clean_fields: list[dict[str, str]] = []
        for item in values.get("fields") or []:
            label = str(item.get("label") or "").strip()[:80]
            if not label:
                continue
            clean_fields.append({"label": label, "value": str(item.get("value") or "").strip()[:255]})
        payload = {
            "enabled": bool(values.get("enabled")),
            "made_in_france": bool(values.get("made_in_france")),
            "fields": clean_fields,
        }
        row = self.db.scalar(select(AppSetting).where(AppSetting.setting_key == _IDENTITY_KEY))
        if row is None:
            row = AppSetting(setting_key=_IDENTITY_KEY)
            self.db.add(row)
        row.setting_value = json.dumps(payload, ensure_ascii=False)
        row.updated_by_user_id = getattr(user, "id", None)
        row.updated_by_username = getattr(user, "username", None)

    # ── Specs Conformité par référence (table dédiée) ───────────────────────
    def specs_for_reference(self, reference_id: int | None) -> list[dict[str, Any]]:
        if not reference_id:
            return []
        rows = self.db.scalars(
            select(ReferenceNameplateSpec)
            .where(ReferenceNameplateSpec.reference_id == reference_id)
            .order_by(ReferenceNameplateSpec.sort_order, ReferenceNameplateSpec.id)
        ).all()
        return [{"id": r.id, "label": r.label, "value": r.value or ""} for r in rows]

    def specs_by_reference_ids(
        self, reference_ids: list[int]
    ) -> dict[int, list[dict[str, Any]]]:
        """Specs groupées par référence (pour la synchro miroir en un accès)."""
        clean = [int(r) for r in reference_ids if r]
        if not clean:
            return {}
        rows = self.db.scalars(
            select(ReferenceNameplateSpec)
            .where(ReferenceNameplateSpec.reference_id.in_(clean))
            .order_by(ReferenceNameplateSpec.sort_order, ReferenceNameplateSpec.id)
        ).all()
        out: dict[int, list[dict[str, Any]]] = {}
        for r in rows:
            out.setdefault(r.reference_id, []).append(
                {"label": r.label, "value": r.value or ""}
            )
        return out

    def replace_specs(self, reference_id: int, rows: list[dict[str, Any]]) -> int:
        """Remplace toutes les lignes de la référence (delete + insert). Sans commit.

        ``rows`` : liste ``{label, value}`` dans l'ordre voulu ; les lignes sans
        libellé sont ignorées. Retour : nombre de lignes conservées."""
        self.db.execute(
            delete(ReferenceNameplateSpec).where(
                ReferenceNameplateSpec.reference_id == reference_id
            )
        )
        kept = 0
        for index, raw in enumerate(rows):
            label = str(raw.get("label") or "").strip()[:80]
            if not label:
                continue
            value = str(raw.get("value") or "").strip()[:255] or None
            self.db.add(
                ReferenceNameplateSpec(
                    reference_id=reference_id, label=label, value=value, sort_order=index
                )
            )
            kept += 1
        return kept
