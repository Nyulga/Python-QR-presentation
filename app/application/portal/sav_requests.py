"""Cas d'usage : dépôt d'une demande SAV depuis l'espace client (lot S8).

Couche : application (SRP spec §14 — ``PortalSavRequestService``).
Dépendances : le PORT de la boîte aux lettres SAV + l'audit portail + le
renifleur d'images (primitive pure du projet, injectée) + l'horloge.

⛔ Décision PO **D9**, la promesse centrale du lot : ce service dépose une
demande dans une BOÎTE AUX LETTRES. Il ne crée **jamais** de dossier SAV, ni de
numéro ``RMA-AAAA-XXXXXX``, et n'appelle aucun code du module RMA. La conversion
en dossier est un geste HUMAIN, fait depuis l'intranet (écran ``/sav/demandes``,
lot S3b), longtemps après.

Étanchéité (le test qui compte) : le produit visé est désigné par un
identifiant OPAQUE déjà résolu et audité côté serveur À PARTIR DE LA SESSION
(``PortalAssetAccessService.authorize_view``) ; ce service RE-VÉRIFIE que le
droit reçu est actif et appartient bien à l'entreprise du compte connecté. Un
identifiant forcé dans le formulaire ne peut donc pas viser le produit d'une
autre entreprise, et le refus porte le MÊME message que « produit inconnu »
(anti-énumération, comme la recherche).

Fichiers fournis par un tiers — c'est la SEULE surface du projet où un client
dépose du binaire. Tous les garde-fous sont ici, AVANT le moindre octet écrit :
nombre de photos borné, taille bornée, **format vérifié sur le contenu réel**
(magic bytes — jamais l'extension ni le ``Content-Type`` annoncé), nom de
fichier assaini, quota par compte sur 24 h glissantes. La lecture BORNÉE du
flux entrant, elle, appartient à la couche de présentation (elle seule tient le
flux) ; ce service reçoit des octets déjà plafonnés.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime, timedelta

from app.core.file_signatures import sniff_image_type
from app.domain.portal.entities import (
    PortalAccount,
    PortalAssetAccess,
    PortalSavRequest,
    PortalSavRequestDraft,
    PortalSavRequestPhoto,
)
from app.domain.portal.errors import SavRequestRejectedError
from app.domain.portal.ports import PortalSavRequestRepositoryPort
from app.domain.portal.rules import (
    ASSET_TYPE_PRODUCT,
    EVENT_SAV_REQUEST_DENIED,
    EVENT_SAV_REQUEST_SUBMITTED,
    OUTCOME_DENIED,
    OUTCOME_SUCCESS,
    generate_opaque_id,
    is_valid_contact_email,
    is_valid_contact_phone,
    mask_serial,
    sanitize_upload_filename,
    utc_now,
)

from .audit import PortalAuditService

# Message UNIQUE de refus « produit » : couvre indistinctement un identifiant
# inconnu, révoqué, ou appartenant à une AUTRE entreprise. Aucune fuite
# d'existence, exactement comme ``GENERIC_NOT_FOUND_MESSAGE`` de la recherche.
GENERIC_ASSET_ERROR = "Produit introuvable ou non accessible."
# Message UNIQUE de refus de quota / débit : ne dit ni combien il en reste, ni
# quand cela repartira — et ne contient AUCUNE donnée saisie par le client.
GENERIC_QUOTA_ERROR = (
    "Trop de demandes envoyées récemment. Merci de réessayer plus tard, ou de "
    "contacter votre interlocuteur habituel."
)

# Bornes de saisie, alignées sur les colonnes de ``demandes_sav`` (base
# principale) : ce qui est accepté ici doit pouvoir y être recopié sans
# troncature ni refus ultérieur.
MAX_CONTACT_NAME = 150
MAX_CONTACT_EMAIL = 190
MAX_CONTACT_PHONE = 50
MAX_PROBLEM = 2000
MIN_PROBLEM = 10


class PortalSavRequestService:
    """Dépose une demande SAV client dans la boîte aux lettres portail."""

    def __init__(
        self,
        requests: PortalSavRequestRepositoryPort,
        audit: PortalAuditService,
        *,
        max_photos: int,
        photo_max_bytes: int,
        daily_quota: int,
        sniff_image: Callable[[bytes], str | None] = sniff_image_type,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._requests = requests
        self._audit = audit
        self._max_photos = max(0, int(max_photos))
        self._photo_max_bytes = max(1, int(photo_max_bytes))
        self._daily_quota = max(1, int(daily_quota))
        self._sniff_image = sniff_image
        self._clock = clock

    # ------------------------------------------------------------------ dépôt

    def submit(
        self,
        account: PortalAccount,
        access: PortalAssetAccess | None,
        *,
        contact_name: str,
        contact_email: str,
        contact_phone: str,
        problem: str,
        photos: Sequence[tuple[bytes, str | None]] = (),
        ip_hash: str | None = None,
        user_agent_hash: str | None = None,
        request_id: str | None = None,
    ) -> PortalSavRequest:
        """Valide puis dépose la demande. Lève ``SavRequestRejectedError`` sinon.

        ``photos`` = séquence de couples ``(octets, nom de fichier annoncé)``.
        Le nom annoncé n'est utilisé qu'après assainissement, et JAMAIS pour
        décider du type : seule la signature du contenu fait foi.

        ⛔ Aucun ``RmaCase`` n'est créé, ici ni ailleurs dans ce chemin.
        """
        # 1) Étanchéité AVANT tout le reste : le droit vient de la session, pas
        #    du formulaire. Un droit inactif ou d'une autre entreprise est
        #    indistinguable d'un identifiant inconnu.
        if (
            access is None
            or not access.is_active
            or access.organization_id != account.organization_id
        ):
            self._deny(account, "asset_not_authorized", ip_hash, user_agent_hash, request_id)
            raise SavRequestRejectedError(GENERIC_ASSET_ERROR, reason="asset_not_authorized")
        if access.asset_type != ASSET_TYPE_PRODUCT:
            # Un bundle est un lot d'expédition, pas un matériel réparable : le
            # SAV se déclare sur un PRODUIT. Même message générique.
            self._deny(account, "asset_not_product", ip_hash, user_agent_hash, request_id)
            raise SavRequestRejectedError(GENERIC_ASSET_ERROR, reason="asset_not_product")

        # 2) Champs de contact et description (bornes = colonnes de demandes_sav).
        name = str(contact_name or "").strip()
        email = str(contact_email or "").strip()
        phone = str(contact_phone or "").strip()
        description = str(problem or "").strip()
        self._validate_text(account, name, email, phone, description, ip_hash,
                            user_agent_hash, request_id)

        # 3) Quota par compte (24 h glissantes, compté EN BASE : un quota
        #    quotidien doit survivre au redémarrage du conteneur public).
        now = self._clock()
        if self._requests.count_submitted_since(
            account.id, since=now - timedelta(days=1)
        ) >= self._daily_quota:
            self._deny(account, "daily_quota", ip_hash, user_agent_hash, request_id)
            raise SavRequestRejectedError(GENERIC_QUOTA_ERROR, reason="daily_quota")

        # 4) Photos : nombre, contenu réel, taille, nom assaini.
        checked = self._check_photos(
            account, photos, ip_hash, user_agent_hash, request_id
        )

        deposited = self._requests.deposit(
            PortalSavRequestDraft(
                public_key=generate_opaque_id(),
                organization_id=account.organization_id,
                account_id=account.id,
                portal_asset_id=access.portal_asset_id,
                normalized_serial=access.normalized_serial,
                contact_name=name,
                contact_email=email,
                contact_phone=phone or None,
                problem_description=description,
                submitted_at=now,
                photos=checked,
            )
        )
        self._audit.record(
            EVENT_SAV_REQUEST_SUBMITTED,
            OUTCOME_SUCCESS,
            account_id=account.id,
            organization_id=account.organization_id,
            asset_type=access.asset_type,
            portal_asset_id=access.portal_asset_id,
            request_id=request_id,
            ip_hash=ip_hash,
            user_agent_hash=user_agent_hash,
            # JAMAIS les coordonnées du client ni la série en clair dans
            # l'audit (spec §6.1) : la série est masquée, le contact absent.
            metadata={
                "serial_masked": mask_serial(access.normalized_serial),
                "photos": len(checked),
            },
        )
        return deposited

    # ------------------------------------------------------------- validations

    def _validate_text(
        self,
        account: PortalAccount,
        name: str,
        email: str,
        phone: str,
        description: str,
        ip_hash: str | None,
        user_agent_hash: str | None,
        request_id: str | None,
    ) -> None:
        """Contrôles de saisie — messages précis (ce sont les champs du client)."""
        if not name or len(name) > MAX_CONTACT_NAME:
            self._reject(
                account, "contact_name", ip_hash, user_agent_hash, request_id,
                f"Nom de contact obligatoire ({MAX_CONTACT_NAME} caractères maximum).",
            )
        if len(email) > MAX_CONTACT_EMAIL or not is_valid_contact_email(email):
            self._reject(
                account, "contact_email", ip_hash, user_agent_hash, request_id,
                "Adresse e-mail invalide.",
            )
        if len(phone) > MAX_CONTACT_PHONE or not is_valid_contact_phone(phone):
            self._reject(
                account, "contact_phone", ip_hash, user_agent_hash, request_id,
                "Numéro de téléphone invalide.",
            )
        if len(description) < MIN_PROBLEM:
            self._reject(
                account, "problem_too_short", ip_hash, user_agent_hash, request_id,
                f"Décrivez le problème en {MIN_PROBLEM} caractères au minimum.",
            )
        if len(description) > MAX_PROBLEM:
            self._reject(
                account, "problem_too_long", ip_hash, user_agent_hash, request_id,
                f"Description trop longue ({MAX_PROBLEM} caractères maximum).",
            )

    def _check_photos(
        self,
        account: PortalAccount,
        photos: Sequence[tuple[bytes, str | None]],
        ip_hash: str | None,
        user_agent_hash: str | None,
        request_id: str | None,
    ) -> tuple[PortalSavRequestPhoto, ...]:
        """Vérifie les photos et renvoie les lignes prêtes à écrire.

        Les fichiers VIDES (champs de formulaire non remplis, que tout
        navigateur envoie quand même) sont ignorés silencieusement : ce n'est
        pas une tentative, c'est un formulaire à 4 emplacements dont 1 est
        rempli.
        """
        candidates = [(bytes(content or b""), name) for content, name in photos]
        candidates = [(content, name) for content, name in candidates if content]
        if len(candidates) > self._max_photos:
            self._reject(
                account, "too_many_photos", ip_hash, user_agent_hash, request_id,
                f"{self._max_photos} photos au maximum par demande.",
            )

        checked: list[PortalSavRequestPhoto] = []
        for content, announced_name in candidates:
            if len(content) > self._photo_max_bytes:
                self._reject(
                    account, "photo_too_large", ip_hash, user_agent_hash, request_id,
                    f"Photo trop volumineuse ({self._photo_max_bytes // (1024 * 1024)} Mo "
                    "au maximum par photo).",
                )
            # LE FORMAT EST VÉRIFIÉ SUR LE CONTENU RÉEL. Ni l'extension ni le
            # type MIME annoncé n'entrent dans cette décision : un exécutable
            # renommé « photo.jpg » et déclaré « image/jpeg » est refusé ici.
            content_type = self._sniff_image(content)
            if content_type is None:
                self._reject(
                    account, "photo_not_an_image", ip_hash, user_agent_hash, request_id,
                    "Seules des images sont acceptées (JPEG, PNG, GIF, WEBP, HEIC).",
                )
            checked.append(
                PortalSavRequestPhoto(
                    id=0,
                    request_id=0,
                    content=content,
                    content_type=str(content_type),
                    size_bytes=len(content),
                    original_filename=sanitize_upload_filename(announced_name),
                )
            )
        return tuple(checked)

    # ------------------------------------------------------------------ refus

    def _deny(
        self,
        account: PortalAccount,
        reason: str,
        ip_hash: str | None,
        user_agent_hash: str | None,
        request_id: str | None,
    ) -> None:
        """Journalise un refus (best-effort — l'audit ne casse jamais le flux)."""
        self._audit.record(
            EVENT_SAV_REQUEST_DENIED,
            OUTCOME_DENIED,
            account_id=account.id,
            organization_id=account.organization_id,
            request_id=request_id,
            ip_hash=ip_hash,
            user_agent_hash=user_agent_hash,
            metadata={"reason": reason},
        )

    def _reject(
        self,
        account: PortalAccount,
        reason: str,
        ip_hash: str | None,
        user_agent_hash: str | None,
        request_id: str | None,
        message: str,
    ) -> None:
        """Journalise puis lève — jamais de retour à l'appelant."""
        self._deny(account, reason, ip_hash, user_agent_hash, request_id)
        raise SavRequestRejectedError(message, reason=reason)


__all__ = [
    "GENERIC_ASSET_ERROR",
    "GENERIC_QUOTA_ERROR",
    "PortalSavRequestService",
]
