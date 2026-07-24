"""Intégration du statut PRODUIT dans le cycle de vie d'un dossier SAV (lot S2).

Couche : application. **Point critique du lot** (brief S2 §5, décision PO D4 :
on réutilise le statut produit ``"SAV"`` existant, aucun nouveau statut).

Règles portées ici :
  - **À l'ajout d'un item** à produit résolu : mémoriser le statut courant du
    produit dans ``rma_items.previous_product_status``, puis passer le produit
    en ``"SAV"``.
  - **Cas piégeux — même série sur plusieurs dossiers actifs** : si le produit
    est DÉJÀ en ``"SAV"`` (retenu par un autre dossier actif), NE PAS mémoriser
    ``"SAV"`` ; récupérer le VRAI statut antérieur propagé depuis l'autre
    dossier. La restauration ne doit JAMAIS produire ``previous == "SAV"``.
  - **À la clôture / annulation / au retrait d'un item** : restaurer le statut
    antérieur UNIQUEMENT si plus aucun AUTRE dossier actif ne retient la série,
    sinon laisser le produit en ``"SAV"``.
  - **À la réouverture** : repasser les produits concernés en ``"SAV"``.

Invariants d'écriture :
  - toute écriture du statut produit passe par
    ``ProductWriteMixin.update_status`` (jamais ``product.statut = ...`` direct)
    et est journalisée via ``ProductLogger`` (ancien → nouveau + motif), comme
    le fait déjà ``return_sav`` (``mobile_batch``) ;
  - AUCUNE machine à états produit globale n'est introduite (hors périmètre).

Ces fonctions ne portent PAS de transaction : elles sont appelées DANS la
transaction du cas d'usage (``cases.py``/``items.py``), pour que muter le
dossier + restaurer N produits + journaliser soit tout-ou-rien.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.domain.constants import SAV_STATUS
from app.domain.models import Product, RmaCase, RmaItem, User
from app.domain.repositories import ProductLogger, ProductRepository
from app.domain.repositories.product_mapper import product_dict
from app.domain.repositories.rma import RmaRepository

# Motifs tracés dans le journal produit (``ProductLogger``, clé ``reason``) :
# ils disent POURQUOI le statut a bougé, pour relire l'historique d'un produit
# indépendamment du dossier SAV.
REASON_OPEN = "rma_open"
REASON_CLOSE = "rma_close"
REASON_CANCEL = "rma_cancel"
REASON_REOPEN = "rma_reopen"
REASON_REMOVE = "rma_remove"

# Action du journal produit (``logs_produits.action``) : identique au flux
# ``return_sav`` mobile, pour une lecture homogène des changements de statut.
_PRODUCT_LOG_ACTION = "status_changed"


def resolve_product(
    db: Session, *, product_id: int | None = None, serial: str | None = None
) -> Product | None:
    """Fiche produit ACTIVE désignée par un item (par id d'abord, sinon série).

    Renvoie ``None`` si aucune fiche vivante ne correspond (série libre inconnue,
    ou fiche mise à la corbeille) : dans ce cas, il n'y a pas de statut produit à
    manipuler, et les appelants n'écrivent rien.
    """
    if product_id is not None:
        product = db.get(Product, product_id)
        if product is not None and product.deleted_at is None:
            return product
    if serial:
        return ProductRepository(db).find_active_by_serial(serial)
    return None


def _write_product_status(
    db: Session,
    user: User,
    product: Product,
    new_status: str,
    *,
    reason: str,
    rma_number: str,
) -> None:
    """Écrit le statut produit (via ``update_status``) et le journalise.

    No-op si le produit est déjà au statut visé : on évite une écriture et une
    ligne de journal inutiles (idempotence des ré-engagements en ``SAV``).
    """
    if product.statut == new_status:
        return
    old_snapshot = product_dict(product)
    ProductRepository(db).update_status(product.serial, new_status, user)
    db.flush()
    ProductLogger(db).log(
        user,
        product.serial,
        _PRODUCT_LOG_ACTION,
        old_snapshot,
        {
            "statut": new_status,
            "from": old_snapshot["statut"],
            "reason": reason,
            "rma": rma_number,
        },
    )


def capture_previous_status(
    repo: RmaRepository, case: RmaCase, product: Product, serial_normalized: str | None
) -> str | None:
    """Statut à mémoriser dans ``previous_product_status`` à l'ajout d'un item.

    - produit pas encore en ``SAV`` : son statut courant (le vrai antérieur) ;
    - produit déjà en ``SAV`` (retenu ailleurs) : le vrai antérieur propagé
      depuis un AUTRE dossier actif ; ``None`` s'il est introuvable (produit mis
      en ``SAV`` hors RMA, p.ex. retour SAV mobile) — jamais ``"SAV"``.
    """
    if product.statut != SAV_STATUS:
        return product.statut
    # Produit déjà en SAV : on ne mémorise SURTOUT PAS "SAV" (la restauration le
    # remettrait en SAV à tort). On récupère le vrai antérieur d'un autre dossier.
    for previous in repo.previous_statuses_for_serial_in_active_cases(
        serial_normalized or "", exclude_case_id=case.id
    ):
        if previous != SAV_STATUS:
            return previous
    return None


def engage_product(db: Session, user: User, case: RmaCase, product: Product) -> None:
    """Passe le produit en ``SAV`` à la prise en charge (no-op s'il y est déjà)."""
    _write_product_status(
        db, user, product, SAV_STATUS, reason=REASON_OPEN, rma_number=case.rma_number
    )


def re_engage_product(db: Session, user: User, case: RmaCase, item: RmaItem) -> None:
    """Réouverture : repasse le produit d'un item en ``SAV`` (le dossier redevient
    actif). ``previous_product_status`` est CONSERVÉ pour la prochaine clôture."""
    serial = item.serial_normalized
    if not serial:
        return
    product = resolve_product(db, product_id=item.product_id, serial=serial)
    if product is None:
        return
    _write_product_status(
        db, user, product, SAV_STATUS, reason=REASON_REOPEN, rma_number=case.rma_number
    )


def restore_or_hold_product(
    db: Session,
    user: User,
    repo: RmaRepository,
    case: RmaCase,
    item: RmaItem,
    *,
    reason: str,
) -> None:
    """Clôture / annulation / retrait : restaure le statut antérieur d'un item si
    plus aucun AUTRE dossier actif ne retient la série, sinon laisse en ``SAV``.

    Garde-fous :
      - série absente → rien à faire (item sans produit identifiable) ;
      - un autre dossier actif retient la série → on laisse le produit en
        ``SAV`` (il est encore pris en charge ailleurs) ;
      - ``previous_product_status`` vide ou (par sécurité) ``"SAV"`` → on ne
        force rien (la restauration ne produit JAMAIS ``"SAV"``) ;
      - fiche produit disparue → rien à écrire.
    """
    serial = item.serial_normalized
    if not serial:
        return
    if repo.has_other_active_case_for_serial(serial, exclude_case_id=case.id):
        return
    previous = item.previous_product_status
    if not previous or previous == SAV_STATUS:
        return
    product = resolve_product(db, product_id=item.product_id, serial=serial)
    if product is None:
        return
    _write_product_status(db, user, product, previous, reason=reason, rma_number=case.rma_number)


__all__ = [
    "REASON_CANCEL",
    "REASON_CLOSE",
    "REASON_OPEN",
    "REASON_REMOVE",
    "REASON_REOPEN",
    "capture_previous_status",
    "engage_product",
    "re_engage_product",
    "resolve_product",
    "restore_or_hold_product",
]
