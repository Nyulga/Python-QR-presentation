"""Repo : plaque signalétique publique (#6).

La plaque est **entièrement personnalisable** depuis l'app (rien codé en dur) :

- **Gabarit GLOBAL** (clé ``app_settings`` ``nameplate_template``) : une liste de
  **sections** (titre libre) → **lignes**. Chaque ligne a un ``kind`` :
    - ``text``  : texte fixe (même valeur pour tous les produits) ;
    - ``field`` : valeur AUTO d'un champ produit (``value`` = clé, ex. ``serial``) ;
    - ``specs`` : se déploie en autant de lignes que la référence COMMERCIALE du
      produit a de **specs** (portée par référence commerciale, table
      ``commercial_reference_nameplate_specs`` — v1.2.0).
  + interrupteurs ``enabled`` (afficher la plaque) et ``made_in_france``.
- **Specs « Conformité » PAR RÉFÉRENCE COMMERCIALE** (libellé + valeur) → table
  ``commercial_reference_nameplate_specs`` (éditées dans la carte de la fenêtre
  « Références commerciales » ; l'ancienne table article reste en base, données
  conservées, lecture abandonnée).

La transaction (commit) est portée par la couche application appelante.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.domain.models import AppSetting, CommercialReferenceNameplateSpec

_IDENTITY_KEY = "nameplate_identity"  # ancien format (rétro-compat lecture)
_TEMPLATE_KEY = "nameplate_template"

# Champs produit sélectionnables pour une ligne ``field`` (clé → libellé par défaut).
# Ordre = ordre du menu déroulant côté réglages.
PRODUCT_FIELD_LABELS: dict[str, str] = {
    "serial": "N° de série",
    "product_family": "Produit",
    "sous_ensemble": "Sous-ensemble",
    "reference_code": "Référence",
    "reference_designation": "Désignation",
    "statut": "Statut",
    "date_fab": "Date de fabrication",
    "client": "Client",
}
_ROW_KINDS = ("text", "field", "specs")

# Pseudo-champ gouvernant les lignes ``specs`` sur le chemin MIROIR (lot P2) :
# une politique de publication qui le contient autorise les specs « Conformité »
# de la référence sur la plaque publique. Même clé que la politique par
# référence (``reference_publication_fields``) — jamais un champ produit.
NAMEPLATE_SPECS_FIELD_KEY = "nameplate_specs"


def _default_template() -> list[dict[str, Any]]:
    """Gabarit de départ (modifiable ensuite entièrement) reproduisant le design."""
    return [
        {
            "title": "Identité",
            "rows": [
                {"label": "Fabricant", "kind": "text", "value": ""},
                {"label": "Adresse", "kind": "text", "value": ""},
                {"label": "Téléphone", "kind": "text", "value": ""},
                {"label": "Contact", "kind": "text", "value": ""},
            ],
        },
        {
            "title": "Identification",
            "rows": [
                {"label": "N° série", "kind": "field", "value": "serial"},
                {"label": "Produit", "kind": "field", "value": "sous_ensemble"},
                {"label": "Référence", "kind": "field", "value": "reference_code"},
                {"label": "Désignation", "kind": "field", "value": "reference_designation"},
            ],
        },
        {
            "title": "Conformité",
            "rows": [
                {"label": "Statut", "kind": "field", "value": "statut"},
                {"label": "", "kind": "specs", "value": ""},
            ],
        },
    ]


class NameplateRepository:
    """Accès aux données de la plaque signalétique (gabarit global + specs réf)."""

    def __init__(self, db: Session) -> None:
        self.db = db

    # ── Gabarit global de la plaque (app_settings) ──────────────────────────
    def template(self) -> dict[str, Any]:
        """Gabarit global : ``{enabled, made_in_france, sections:[{title, rows:[...]}]}``.

        Rétro-compatible : si aucun gabarit mais un ancien ``nameplate_identity``
        (format à ``fields``) existe, on le convertit ; sinon gabarit par défaut.
        """
        row = self.db.scalar(select(AppSetting).where(AppSetting.setting_key == _TEMPLATE_KEY))
        data: dict[str, Any] = {}
        if row and row.setting_value:
            try:
                loaded = json.loads(row.setting_value)
                if isinstance(loaded, dict):
                    data = loaded
            except (ValueError, TypeError):
                data = {}
        sections = self._clean_sections(data.get("sections")) if data else []
        enabled = bool(data.get("enabled", False))
        made_in_france = bool(data.get("made_in_france", True))
        if not data:
            # Pas de gabarit : tenter la conversion de l'ancien format identité.
            legacy = self.db.scalar(
                select(AppSetting).where(AppSetting.setting_key == _IDENTITY_KEY)
            )
            if legacy and legacy.setting_value:
                try:
                    old = json.loads(legacy.setting_value)
                except (ValueError, TypeError):
                    old = {}
                if isinstance(old, dict):
                    enabled = bool(old.get("enabled", False))
                    made_in_france = bool(old.get("made_in_france", True))
                    sections = self._legacy_to_sections(old)
            if not sections:
                sections = _default_template()
        return {"enabled": enabled, "made_in_france": made_in_france, "sections": sections}

    @staticmethod
    def _legacy_to_sections(old: dict[str, Any]) -> list[dict[str, Any]]:
        """Convertit l'ancien format identité (fields) → sections du gabarit."""
        id_rows: list[dict[str, str]] = []
        for item in old.get("fields") or []:
            if isinstance(item, dict) and str(item.get("label") or "").strip():
                id_rows.append(
                    {"label": str(item["label"]).strip(), "kind": "text", "value": str(item.get("value") or "")}
                )
        sections = _default_template()
        if id_rows:
            sections[0]["rows"] = id_rows  # remplace la section Identité
        return sections

    @classmethod
    def _clean_sections(cls, raw_sections: Any) -> list[dict[str, Any]]:
        """Normalise/valide les sections reçues (titres + lignes typées)."""
        out: list[dict[str, Any]] = []
        if not isinstance(raw_sections, list):
            return out
        for sec in raw_sections:
            if not isinstance(sec, dict):
                continue
            title = str(sec.get("title") or "").strip()[:80]
            rows: list[dict[str, str]] = []
            for r in sec.get("rows") or []:
                if not isinstance(r, dict):
                    continue
                kind = str(r.get("kind") or "text").strip()
                if kind not in _ROW_KINDS:
                    kind = "text"
                value = str(r.get("value") or "").strip()
                label = str(r.get("label") or "").strip()[:80]
                if kind == "field" and value not in PRODUCT_FIELD_LABELS:
                    continue  # champ produit inconnu → ligne ignorée
                if kind == "text" and not label:
                    continue  # ligne texte sans libellé → ignorée
                # Flag « affichage obligatoire » (mission fiche-plaque unique, D3).
                # ⚠️ Sans cette ligne, ``mandatory`` — clé hors whitelist — serait
                # SILENCIEUSEMENT effacé à chaque sauvegarde (piège n°1 du brief).
                # Défaut ``False``. N'affecte JAMAIS l'affichage (``resolve_sections``
                # reste l'autorité) : il ne sert qu'au verrou éditeur + à l'alerte.
                mandatory = bool(r.get("mandatory"))
                rows.append(
                    {"label": label, "kind": kind, "value": value[:255], "mandatory": mandatory}
                )
            # Une section vide (ni titre ni ligne) est ignorée.
            if title or rows:
                out.append({"title": title, "rows": rows})
        return out

    def set_template(
        self, values: dict[str, Any], user: Any, *, can_edit_mandatory: bool = True
    ) -> None:
        """Enregistre le gabarit global (sans commit).

        ``can_edit_mandatory`` (mission fiche-plaque unique, D3) : quand ``False``
        (utilisateur ``reglages.modifier`` sans ``reglages.systeme``), la structure
        des lignes ``mandatory`` est **gelée** sur le gabarit stocké. L'utilisateur
        peut éditer librement le contenu non obligatoire, mais le POST ne peut NI
        poser/retirer un ``mandatory``, NI supprimer une ligne aujourd'hui
        obligatoire (garde-fou serveur, ne fait jamais confiance au client).
        """
        sections = self._clean_sections(values.get("sections"))
        if not can_edit_mandatory:
            sections = self._merge_preserving_mandatory(self.template()["sections"], sections)
        payload = {
            "enabled": bool(values.get("enabled")),
            "made_in_france": bool(values.get("made_in_france")),
            "sections": sections,
        }
        row = self.db.scalar(select(AppSetting).where(AppSetting.setting_key == _TEMPLATE_KEY))
        if row is None:
            row = AppSetting(setting_key=_TEMPLATE_KEY)
            self.db.add(row)
        row.setting_value = json.dumps(payload, ensure_ascii=False)
        row.updated_by_user_id = getattr(user, "id", None)
        row.updated_by_username = getattr(user, "username", None)

    @staticmethod
    def _row_signature(row: dict[str, Any]) -> tuple[str, ...]:
        """Signature stable d'une ligne pour rapprocher gabarit stocké ↔ soumis.

        Sans identifiant de ligne persistant, on identifie une ligne obligatoire
        par sa nature : le champ produit visé (``field``), le type seul
        (``specs``), ou le libellé (``text``, insensible à la casse)."""
        kind = str(row.get("kind") or "text")
        if kind == "field":
            return ("field", str(row.get("value") or ""))
        if kind == "specs":
            return ("specs",)
        return ("text", str(row.get("label") or "").strip().lower())

    @classmethod
    def _merge_preserving_mandatory(
        cls,
        stored_sections: list[dict[str, Any]],
        incoming_sections: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Fusion « obligatoire gelé » pour une sauvegarde NON habilitée (D3).

        La structure obligatoire du gabarit stocké est intouchable : le contenu
        entrant pilote uniquement les lignes NON obligatoires. Toute assertion
        ``mandatory`` du client est ignorée (il ne peut pas en poser), et toute
        ligne obligatoire stockée absente de la soumission est réintroduite (il
        ne peut pas la supprimer). Section rapprochée par titre normalisé.
        """

        def norm(title: Any) -> str:
            return str(title or "").strip().lower()

        # norm(titre) → (titre d'origine, lignes obligatoires stockées).
        stored_mandatory_by_title: dict[str, tuple[str, list[dict[str, Any]]]] = {}
        for sec in stored_sections:
            mand = [dict(r) for r in sec.get("rows") or [] if r.get("mandatory")]
            if mand:
                key = norm(sec.get("title"))
                existing = stored_mandatory_by_title.get(key)
                if existing is None:
                    stored_mandatory_by_title[key] = (str(sec.get("title") or ""), mand)
                else:
                    existing[1].extend(mand)

        out: list[dict[str, Any]] = []
        incoming_titles: set[str] = set()
        for sec in incoming_sections:
            title_key = norm(sec.get("title"))
            incoming_titles.add(title_key)
            mandatory_here = {
                cls._row_signature(r): r
                for r in (stored_mandatory_by_title.get(title_key, ("", []))[1])
            }
            seen: set[tuple[str, ...]] = set()
            rows: list[dict[str, Any]] = []
            for raw in sec.get("rows") or []:
                # Le client ne peut jamais AFFIRMER une obligation.
                candidate = {**raw, "mandatory": False}
                signature = cls._row_signature(candidate)
                if signature in mandatory_here:
                    rows.append(dict(mandatory_here[signature]))  # version stockée gagne
                    seen.add(signature)
                else:
                    rows.append(candidate)
            # Lignes obligatoires que la soumission a tenté de supprimer → réintroduites.
            for signature, stored_row in mandatory_here.items():
                if signature not in seen:
                    rows.append(dict(stored_row))
            out.append({"title": str(sec.get("title") or ""), "rows": rows})

        # Section entière retirée alors qu'elle portait des lignes obligatoires → réintroduite.
        for title_key, (orig_title, mand) in stored_mandatory_by_title.items():
            if title_key not in incoming_titles:
                out.append({"title": orig_title, "rows": [dict(r) for r in mand]})
        return out

    @staticmethod
    def resolve_sections(
        sections: list[dict[str, Any]],
        product_values: dict[str, Any],
        reference_specs: list[dict[str, Any]],
        allowed_fields: set[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Résout le gabarit pour UN produit → sections de ``{label, value}`` concrètes.

        - ``text``  : valeur telle quelle ;
        - ``field`` : valeur du champ produit (``product_values[value]``) ;
        - ``specs`` : déployé en une ligne par spec de la référence.
        Les lignes à valeur vide sont conservées (le template décide de l'affichage) ;
        les sections sans aucune ligne résolue sont retirées.

        ``allowed_fields`` (gouvernance de publication) : liste blanche
        optionnelle des clés autorisées, appliquée UNIQUEMENT sur le chemin
        miroir. Défaut ``None`` = **aucune contrainte** — la fiche produit
        interne (qui n'appelle cette méthode qu'avec les 3 premiers arguments)
        n'est jamais affectée. Les lignes ``field`` sont filtrées par leur clé
        produit ; les lignes ``specs`` par le pseudo-champ
        ``NAMEPLATE_SPECS_FIELD_KEY`` de la politique de la référence (lot P2).
        Les lignes ``text`` (identité fabricant) restent libres, jamais filtrées.
        """
        resolved: list[dict[str, Any]] = []
        for sec in sections:
            rows_out: list[dict[str, str]] = []
            for r in sec.get("rows") or []:
                kind = r.get("kind")
                if kind == "specs":
                    if (
                        allowed_fields is not None
                        and NAMEPLATE_SPECS_FIELD_KEY not in allowed_fields
                    ):
                        continue
                    for spec in reference_specs:
                        if str(spec.get("label") or "").strip():
                            rows_out.append(
                                {"label": str(spec["label"]), "value": str(spec.get("value") or "")}
                            )
                elif kind == "field":
                    key = str(r.get("value") or "")
                    if allowed_fields is not None and key not in allowed_fields:
                        continue
                    label = str(r.get("label") or "").strip() or PRODUCT_FIELD_LABELS.get(key, key)
                    val = product_values.get(key)
                    val = "" if val is None else str(val)
                    if val.strip():
                        rows_out.append({"label": label, "value": val})
                else:  # text
                    label = str(r.get("label") or "").strip()
                    if label:
                        rows_out.append({"label": label, "value": str(r.get("value") or "")})
            if rows_out:
                resolved.append({"title": str(sec.get("title") or ""), "rows": rows_out})
        return resolved

    # ── Specs Conformité par référence COMMERCIALE (table dédiée) ───────────
    # v1.2.0 : la plaque est publique → les specs suivent la référence
    # COMMERCIALE (``commercial_reference_nameplate_specs``). L'ancienne table
    # article ``reference_nameplate_specs`` RESTE en base (données conservées,
    # copiées par la migration 0026) mais n'est plus lue par personne.
    def specs_for_commercial_reference(
        self, commercial_reference_id: int | None
    ) -> list[dict[str, Any]]:
        if not commercial_reference_id:
            return []
        rows = self.db.scalars(
            select(CommercialReferenceNameplateSpec)
            .where(CommercialReferenceNameplateSpec.reference_id == commercial_reference_id)
            .order_by(
                CommercialReferenceNameplateSpec.sort_order,
                CommercialReferenceNameplateSpec.id,
            )
        ).all()
        return [{"id": r.id, "label": r.label, "value": r.value or ""} for r in rows]

    def specs_by_commercial_reference_ids(
        self, commercial_reference_ids: list[int]
    ) -> dict[int, list[dict[str, Any]]]:
        """Specs groupées par référence commerciale (synchro miroir en un accès)."""
        clean = [int(r) for r in commercial_reference_ids if r]
        if not clean:
            return {}
        rows = self.db.scalars(
            select(CommercialReferenceNameplateSpec)
            .where(CommercialReferenceNameplateSpec.reference_id.in_(clean))
            .order_by(
                CommercialReferenceNameplateSpec.sort_order,
                CommercialReferenceNameplateSpec.id,
            )
        ).all()
        out: dict[int, list[dict[str, Any]]] = {}
        for r in rows:
            out.setdefault(r.reference_id, []).append(
                {"label": r.label, "value": r.value or ""}
            )
        return out

    def replace_commercial_specs(
        self, commercial_reference_id: int, rows: list[dict[str, Any]]
    ) -> int:
        """Remplace toutes les lignes de la commerciale (delete + insert). Sans commit.

        ``rows`` : liste ``{label, value}`` dans l'ordre voulu ; les lignes sans
        libellé sont ignorées. Retour : nombre de lignes conservées."""
        self.db.execute(
            delete(CommercialReferenceNameplateSpec).where(
                CommercialReferenceNameplateSpec.reference_id == commercial_reference_id
            )
        )
        kept = 0
        for index, raw in enumerate(rows):
            label = str(raw.get("label") or "").strip()[:80]
            if not label:
                continue
            value = str(raw.get("value") or "").strip()[:255] or None
            self.db.add(
                CommercialReferenceNameplateSpec(
                    reference_id=commercial_reference_id,
                    label=label,
                    value=value,
                    sort_order=index,
                )
            )
            kept += 1
        return kept
