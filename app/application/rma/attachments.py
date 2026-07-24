"""Cas d'usage : pièces jointes d'un dossier SAV (validation AVANT stockage).

Couche : application. Module métier : SAV / RMA.
Le repository stocke le binaire SANS contrôle (LONGBLOB) : c'est ce cas d'usage
qui valide AVANT (brief §6) —
  - photos : ``sniff_image_type`` (magic bytes JPEG/PNG/GIF/WEBP/HEIC), le
    ``content_type`` réel est déduit de la signature ;
  - documents : signature ``%PDF-`` ;
  - taille : plafond par ``settings`` (photo vs document) ;
  - quota : nombre max de PJ par dossier (``settings``).
Suppression LOGIQUE (décision PO D7). Ajouter/supprimer une PJ reste permis sur
un dossier terminal (pièce d'un dossier clos).
"""

from __future__ import annotations

import re

from sqlalchemy.orm import Session

from app.application.rma._shared import record_event
from app.core.config import get_settings
from app.core.file_signatures import sniff_image_type
from app.core.uow import transaction
from app.domain.models import RmaAttachment, RmaCase, User
from app.domain.repositories.rma import RmaRepository
from app.domain.rma.constants import (
    ATTACHMENT_KIND_PHOTO,
    ATTACHMENT_KINDS,
    DEFAULT_VISIBILITY,
    EVENT_ATTACHMENT_ADDED,
    EVENT_ATTACHMENT_REMOVED,
    VISIBILITIES,
)
from app.domain.rma.errors import AttachmentValidationError, InvalidRmaValueError

# Signature d'un PDF (mêmes octets que ``quality_rules.set_procedure_pdf``).
_PDF_MAGIC = b"%PDF-"


def _clean_filename(filename: str | None) -> str | None:
    """Nettoie un nom de fichier (retire tout chemin, borne le jeu de caractères).

    Retourne ``None`` si rien d'exploitable. Aucune traversée de répertoire
    possible (le binaire vit en base), mais un nom propre évite les surprises à
    l'affichage / au téléchargement (S3/S5).
    """
    base = str(filename or "").split("/")[-1].split("\\")[-1].strip()
    base = re.sub(r"[^A-Za-z0-9._-]+", "-", base).strip("-")
    return base[:200] or None


def add_attachment(
    db: Session,
    user: User,
    case: RmaCase,
    *,
    content: bytes,
    kind: str,
    filename: str | None = None,
    visibility: str = DEFAULT_VISIBILITY,
    rma_item_id: int | None = None,
) -> RmaAttachment:
    """Valide puis stocke une pièce jointe ; émet ``EVENT_ATTACHMENT_ADDED``.

    Lève ``InvalidRmaValueError`` (kind/visibilité hors vocabulaire) ou
    ``AttachmentValidationError`` (vide, type non autorisé, hors-taille, quota
    atteint) AVANT tout appel au repository.
    """
    if kind not in ATTACHMENT_KINDS:
        raise InvalidRmaValueError("kind", kind, ATTACHMENT_KINDS)
    if visibility not in VISIBILITIES:
        raise InvalidRmaValueError("visibility", visibility, VISIBILITIES)

    if not content:
        raise AttachmentValidationError("Pièce jointe vide.")
    payload = bytes(content)
    settings = get_settings()

    if kind == ATTACHMENT_KIND_PHOTO:
        content_type = sniff_image_type(payload)
        if content_type is None:
            raise AttachmentValidationError(
                "Le fichier n'est pas une image valide (signature invalide)."
            )
        max_bytes = settings.rma_attachment_max_bytes
    else:  # ATTACHMENT_KIND_DOCUMENT
        if not payload[:5].startswith(_PDF_MAGIC):
            raise AttachmentValidationError("Le document doit être un PDF valide.")
        content_type = "application/pdf"
        max_bytes = settings.rma_document_max_bytes

    if len(payload) > max_bytes:
        raise AttachmentValidationError(
            f"Pièce jointe trop volumineuse (max {max_bytes} octets)."
        )

    repo = RmaRepository(db)
    if repo.count_attachments(case.id) >= settings.rma_max_attachments_per_case:
        raise AttachmentValidationError(
            f"Quota de pièces jointes atteint (max {settings.rma_max_attachments_per_case} par dossier)."
        )

    clean_name = _clean_filename(filename)
    with transaction(db):
        attachment = repo.add_attachment(
            case,
            content=payload,
            kind=kind,
            visibility=visibility,
            rma_item_id=rma_item_id,
            content_type=content_type,
            filename=clean_name,
            uploaded_by_user_id=getattr(user, "id", None),
            uploaded_by_username=getattr(user, "username", None),
        )
        record_event(
            repo,
            case,
            user,
            EVENT_ATTACHMENT_ADDED,
            rma_item_id=rma_item_id,
            description="Pièce jointe ajoutée",
            event_metadata={
                "attachment_id": attachment.id,
                "kind": kind,
                "visibility": visibility,
                "content_type": content_type,
                "size_bytes": len(payload),
            },
        )
    return attachment


def delete_attachment(
    db: Session, user: User, case: RmaCase, attachment: RmaAttachment
) -> None:
    """Supprime LOGIQUEMENT une pièce jointe (le binaire reste : c'est une preuve).

    Émet ``EVENT_ATTACHMENT_REMOVED``.
    """
    repo = RmaRepository(db)
    with transaction(db):
        repo.soft_delete_attachment(attachment)
        record_event(
            repo,
            case,
            user,
            EVENT_ATTACHMENT_REMOVED,
            rma_item_id=attachment.rma_item_id,
            description="Pièce jointe supprimée",
            event_metadata={"attachment_id": attachment.id},
        )


__all__ = ["add_attachment", "delete_attachment"]
