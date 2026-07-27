"""Parametres de synchronisation du miroir public (etat et resultats)."""

from __future__ import annotations

import json
from typing import Any


from app.domain.models import (
    User,
    utc_now,
)


# ---------------------------------------------------------------------------
# Consultation client SAV (lot S5) — LISTE BLANCHE EN DUR
# ---------------------------------------------------------------------------
# Ces trois champs sont la STRUCTURE de la page publique d'un dossier : sans eux
# elle n'a aucun sens. Ils sont projetes des que l'interrupteur est allume, et ne
# sont PAS cochables (aucune case dans l'UI, aucune cle acceptee dans le JSON).
# Le statut est publie sous son LIBELLE FRANCAIS, jamais sous sa cle technique.
RMA_PUBLIC_STRUCTURE_FIELDS: dict[str, str] = {
    "rma_number": "Numero de dossier",
    "status": "Statut",
    "opened_at": "Date d'ouverture",
}

# Champs OPTIONNELS : les seuls que le super-admin peut cocher. DECOCHES par
# defaut. Toute cle absente de ce dictionnaire est IGNOREE au chargement des
# reglages (cf. ``clean_rma_public_fields``) : une ecriture directe en base ne
# peut donc pas faire sortir un champ non prevu ici. C'est la lecon du 24
# juillet — une liste blanche stricte, jamais une liste noire.
#
# Ce qui n'y figure PAS ne franchit JAMAIS la cloison, quelle que soit la
# configuration (exclusion structurelle, cf. brief S5 §3.2) : diagnostic, action
# menee, resultat, technicien, etat esthetique, accessoires, commentaires
# ``internal``, TOUTES les pieces jointes, TOUT le journal d'evenements, contact,
# priorite, affectataire, ``demande_sav_id`` et tout identifiant interne.
RMA_PUBLIC_FIELDS: dict[str, dict[str, str]] = {
    "received_at": {
        "label": "Date de reception",
        "source": "rma_cases.received_at",
    },
    "closed_at": {
        "label": "Date de cloture",
        "source": "rma_cases.closed_at",
    },
    "resolution": {
        "label": "Resolution",
        "source": "rma_cases.resolution (libelle FR)",
    },
    "client_name": {
        "label": "Nom du client",
        "source": "rma_cases.client_name",
    },
    "product_serials": {
        "label": "Numeros de serie des produits",
        "source": "rma_items.serial_normalized",
    },
    "product_designations": {
        "label": "Designation des produits",
        "source": "product_references.designation / Serial_Number.produit",
    },
    "declared_fault": {
        "label": "Panne declaree",
        "source": "rma_items.declared_fault",
    },
    "comments": {
        "label": "Messages du SAV (commentaires « Visible par le client »)",
        "source": "rma_comments (visibility='customer')",
    },
}

# Libelle NEUTRE de l'auteur d'un commentaire projete : jamais le nom d'un
# utilisateur interne (invariant §4.8 du brief S5).
RMA_PUBLIC_COMMENT_AUTHOR_LABEL = "Service SAV"


def clean_rma_public_fields(fields: Any) -> list[str]:
    """Filtre une liste de champs SAV publics par la liste blanche EN DUR.

    Applique a la LECTURE des reglages comme a leur ECRITURE : un champ inconnu
    (typo, cle retiree du code, ecriture directe en base) est simplement absent
    du resultat. L'ordre de ``RMA_PUBLIC_FIELDS`` est impose (affichage stable,
    independant de l'ordre de saisie) et les doublons sont ecrases.
    """
    if not isinstance(fields, list):
        return []
    wanted = {str(value) for value in fields}
    return [key for key in RMA_PUBLIC_FIELDS if key in wanted]


class MirrorSyncSettingsMixin:
    """Parametres de synchronisation du miroir public (etat et resultats)."""

    MIRROR_SYNC_SETTINGS = "mirror_sync_settings"

    # Rappels de la liste blanche S5, accessibles depuis le repository (UI des
    # reglages et service de synchro) sans importer le module a la main.
    RMA_PUBLIC_FIELDS = RMA_PUBLIC_FIELDS
    RMA_PUBLIC_STRUCTURE_FIELDS = RMA_PUBLIC_STRUCTURE_FIELDS

    DEFAULT_MIRROR_SYNC_SETTINGS = {
        "enabled": False,
        "datasets": ["public_product_sheet"],
        "last_run_at": "",
        "last_status": "",
        "last_message": "",
        "last_counts": {},
        # Durcissement P1-2 : horodatage du DERNIER SUCCÈS uniquement (distinct
        # de last_run_at, posé à chaque tentative) — sert de base au calcul de
        # fraîcheur de `/health/ready`.
        "last_success_at": "",
        # Consultation client SAV (lot S5). Interrupteur MAITRE, ETEINT par
        # defaut : le lot part en production inactif (decision PO 2026-07-25).
        # Il ne gouverne pas l'affichage mais la COPIE — eteint, la synchro PURGE
        # les deux tables miroir SAV (s'il ne masquait que la page, les donnees
        # seraient deja sorties).
        "rma_public_enabled": False,
        # Sous-ensemble de RMA_PUBLIC_FIELDS ; vide par defaut (tout decoche).
        "rma_public_fields": [],
    }

    def mirror_sync_settings(self) -> dict[str, Any]:
        settings = dict(self.DEFAULT_MIRROR_SYNC_SETTINGS)
        raw = self.get(self.MIRROR_SYNC_SETTINGS, "")
        if raw:
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = {}
            if isinstance(parsed, dict):
                settings.update(parsed)
        datasets = settings.get("datasets", [])
        if not isinstance(datasets, list):
            datasets = []
        settings["datasets"] = [str(value) for value in datasets if str(value).strip()]
        settings["enabled"] = bool(settings.get("enabled"))
        counts = settings.get("last_counts", {})
        settings["last_counts"] = counts if isinstance(counts, dict) else {}
        # Lot S5 — le CHARGEUR filtre : un champ hors liste blanche ecrit
        # directement en base (ou reste d'une version anterieure du code) est
        # ignore ici, donc jamais projete. Ne jamais deplacer ce filtre vers la
        # seule ecriture : le JSON stocke n'est pas une source de confiance.
        settings["rma_public_enabled"] = bool(settings.get("rma_public_enabled"))
        settings["rma_public_fields"] = clean_rma_public_fields(
            settings.get("rma_public_fields")
        )
        return settings

    def set_mirror_sync_settings(
        self,
        enabled: bool,
        datasets: list[str],
        user: User,
        *,
        rma_public_enabled: bool | None = None,
        rma_public_fields: list[str] | None = None,
    ) -> dict[str, Any]:
        """Enregistre la config de synchro miroir.

        ``rma_public_enabled`` / ``rma_public_fields`` (lot S5) sont OPTIONNELS :
        laisses a ``None``, la configuration SAV en place est conservee telle
        quelle — un appelant qui ne connait pas ce bloc ne peut pas l'effacer par
        omission. Le formulaire des reglages, lui, les passe toujours (une case
        absente du POST = decochee).
        """
        current = self.mirror_sync_settings()
        current["enabled"] = bool(enabled)
        current["datasets"] = datasets
        if rma_public_enabled is not None:
            current["rma_public_enabled"] = bool(rma_public_enabled)
        if rma_public_fields is not None:
            current["rma_public_fields"] = clean_rma_public_fields(rma_public_fields)
        self.set(self.MIRROR_SYNC_SETTINGS, json.dumps(current, ensure_ascii=False), user)
        return current

    def set_mirror_sync_result(
        self,
        status: str,
        message: str,
        counts: dict[str, int] | None = None,
        user: User | None = None,
    ) -> None:
        current = self.mirror_sync_settings()
        now = utc_now().isoformat()
        current["last_run_at"] = now
        current["last_status"] = status[:40]
        current["last_message"] = message[:500]
        current["last_counts"] = counts or {}
        if status == "ok":
            current["last_success_at"] = now
        self.set(self.MIRROR_SYNC_SETTINGS, json.dumps(current, ensure_ascii=False), user)
