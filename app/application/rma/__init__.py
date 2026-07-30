"""Cas d'usage du module SAV / RMA (lot S2).

Couche : application. Chaque sous-module porte un pan du cycle de vie d'un
dossier SAV et **sa transaction** (``core/uow.transaction``) : création / édition
/ affectation / transitions (``cases``), produits pris en charge et leur
réception / diagnostic (``items``), commentaires (``comments``), pièces jointes
(``attachments``), conversion d'une demande publique (``conversion``), et
l'intégration du statut produit — le point critique du lot (``product_status``).

Le lot S4 y ajoute ``public_token`` : maîtrise du lien public du dossier
(régénération / révocation) et trace de la génération d'étiquette.

Aucune permission n'est vérifiée ici : les guards ``require_web_user`` /
``require_api_user`` seront posés AUTOUR de ces fonctions par les lots S3 (web)
et S6 (mobile). Ce paquet est le contrat applicatif interne qu'ils consomment.

Ce ``__init__`` re-exporte la surface publique pour que les couches supérieures
écrivent ``from app.application.rma import create_case`` sans dépendre du
découpage en fichiers.
"""

from app.application.rma.attachments import add_attachment, delete_attachment
from app.application.rma.cases import (
    assign_case,
    cancel_case,
    close_case,
    create_case,
    reopen_case,
    transition_status,
    update_case,
)
from app.application.rma.comments import add_comment, delete_comment
from app.application.rma.conversion import convert_demande_to_case
from app.application.rma.items import (
    add_item,
    diagnose_item,
    receive_item,
    remove_item,
)
from app.application.rma.mobile import add_mobile_item, create_mobile_case_with_item
from app.application.rma.portal_intake import (
    PortalIntakeSummary,
    collect_portal_sav_requests,
    run_portal_sav_intake_once,
    transfer_portal_photos_to_case,
)
from app.application.rma.public_token import (
    record_label_printed,
    regenerate_public_token,
    revoke_public_token,
)

__all__ = [
    "PortalIntakeSummary",
    "add_attachment",
    "add_comment",
    "add_item",
    "add_mobile_item",
    "assign_case",
    "cancel_case",
    "close_case",
    "collect_portal_sav_requests",
    "convert_demande_to_case",
    "create_case",
    "create_mobile_case_with_item",
    "delete_attachment",
    "delete_comment",
    "diagnose_item",
    "receive_item",
    "record_label_printed",
    "regenerate_public_token",
    "remove_item",
    "reopen_case",
    "revoke_public_token",
    "run_portal_sav_intake_once",
    "transfer_portal_photos_to_case",
    "transition_status",
    "update_case",
]
