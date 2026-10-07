"""Logique de sauvegarde produit partagée web/mobile (audit A09).

Les routes ``/admin/save`` (web) et ``/api/mobile/product/save`` (mobile)
dupliquaient la **validation du passage en stock** : mêmes contrôles, mêmes
messages, seule la forme de la réponse d'erreur differe (redirection HTML vs
JSON ``ApiError``).

Ce service centralise cette regle metier. Le parsing des entrees (formulaire vs
JSON) et le mapping de l'erreur vers la réponse restent propres à chaque route :
elles attrapent ``ProductStockTransitionError`` et la traduisent dans leur
format (``redirect_to`` ou ``ApiError``).

Phase 2 : le cœur ``upsert_admin`` / ``upsert_operator`` vit maintenant ici avec
les champs personnalises, les logs et le reset QC. Ce chemin execute du SQL MySQL
``ON DUPLICATE KEY UPDATE`` : il garde donc un filet MariaDB dedie.

⚠️ Vague 3 (SKILL §15) : ce service NE décide PLUS de la transaction (plus de
``commit``). La validation appartient au cas d'usage application
``app.application.product.enregistrer_produit`` qui l'enveloppe.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.domain.constants import (
    FINISHED_MANUFACTURING_STATUS,
    PUBLIC_MIRROR_STATUSES,
    QUALITY_IN_PROGRESS_STATUS,
    STOCK_LOCATION,
    UNASSIGNED_PRODUCT,
)
from app.domain.models import User
from app.domain.repositories import (
    BundleRepository,
    ManufacturingSheetRepository,
    ProductFieldRepository,
    ProductLogger,
    ProductRepository,
    QualityControlRepository,
    QualityControlRuleRepository,
    product_dict,
)


class ProductStockTransitionError(Exception):
    """Passage en stock refusé. ``message`` est destiné à l'utilisateur final."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class ProductChangeRefusedError(ProductStockTransitionError):
    """Changement de type produit refusé : la série est déjà sortie de l'entreprise.

    Hérite VOLONTAIREMENT de ``ProductStockTransitionError`` : les deux routes
    (web ``/admin/save`` et mobile ``/api/mobile/product/save``) savent déjà
    traduire cette exception dans leur format (redirection avec message /
    ``ApiError`` 409). Le contrat mobile n'accueille donc AUCUN format nouveau —
    seul le texte du message change (l'APK 1.2.1 n'est pas rebâtie pour ce lot).
    """


# ───────────────────── La règle d'intégrité, source UNIQUE ────────────────────
#
# LOT H : la règle posée par le lot 1.45.0 vivait dans ``persist`` seul, donc
# seuls les canaux qui passent par ``persist`` l'appliquaient. Elle est extraite
# ICI, au niveau module, en deux fonctions PURES (aucune écriture, aucune
# session) : ``persist`` ci-dessous les appelle, l'import CSV
# (``app/domain/services/product_import_service.py``) les appelle aussi.
# Personne ne la recopie — il n'existe qu'un seul endroit où le prédicat et le
# refus sont écrits. Le comportement de ``persist`` est INCHANGÉ : ces fonctions
# contiennent mot pour mot la condition et le message qui y étaient.


def product_identity_changed(previous_product: str | None, new_product: str) -> bool:
    """Vrai si l'écriture REMPLACE le type produit d'une série déjà affectée.

    Une PREMIÈRE affectation (produit précédent absent, ou « non affecté ») n'est
    pas un remplacement : il n'y a pas d'identité à faire retomber. C'est la
    frontière exacte entre « on affecte » et « on réécrit », et elle doit être la
    même sur tous les canaux — d'où cette fonction unique.
    """
    return previous_product not in (None, UNASSIGNED_PRODUCT) and previous_product != new_product


def refuse_product_change_when_delivered(
    *, serial: str, product_name: str, statut: str | None
) -> None:
    """Refuse le changement de type produit d'une série sortie de l'entreprise.

    Périmètre du refus = ``PUBLIC_MIRROR_STATUSES`` (``Expédié`` et tout l'aval).
    Ce n'est pas une liste réécrite à la main : ce sont EXACTEMENT les statuts
    publiés au miroir public, donc ceux pour lesquels une fiche publique existe
    déjà chez le client (étiquette collée, QR, packing list, parfois un dossier
    SAV). Si le périmètre du miroir évolue, le refus suit automatiquement. *On
    peut retoucher un produit encore chez nous ; on ne réécrit pas ce qu'un
    client a reçu* — la réponse métier à un vrai besoin est un NOUVEAU numéro de
    série, pas la réécriture de l'ancien.

    Ne lève QUE ``ProductChangeRefusedError``, et n'écrit rien : l'appelant reste
    libre de traduire le refus dans son format (409 mobile, message web,
    ligne rejetée d'un rapport d'import).
    """
    current = str(statut or "").strip()
    if current not in PUBLIC_MIRROR_STATUSES:
        return
    raise ProductChangeRefusedError(
        f"Changement de produit refuse : la serie {serial} est au statut "
        f"« {current} », elle est sortie de l'entreprise et sa fiche publique "
        "est deja chez le client. Creez un nouveau numero de serie pour "
        f"« {product_name} »."
    )


@dataclass
class ProductSaveCommand:
    """Commande normalisée de sauvegarde produit (audit A09 phase 2).

    Construite par chaque route APRÈS son parsing spécifique (formulaire web vs
    JSON mobile) et la dérivation statut/emplacement. Le service ``persist`` ne
    voit plus la plateforme : il applique le cœur métier identique aux deux.
    """

    serial: str
    product_name: str
    product_category_id: int | None
    product_family_id: int | None
    status_value: str
    emplacement_value: str
    client_value: str
    date_fab_value: str
    ordre_fabrication_value: str
    commentaire: str
    # ⚠️ Nom HISTORIQUE, conservé pour ne pas remuer le contrat de la commande :
    # depuis 1.42.0 ce drapeau ne vient plus d'un NOM DE RÔLE mais de la
    # permission ``produits.creer``, résolue par l'appelant — sur les DEUX
    # chemins (web ``app/web/routes/admin.py`` et API mobile
    # ``app/api/routes/product.py``). Lire « agit en administrateur des
    # produits », jamais « porte le rôle admin ».
    is_admin: bool
    user: User
    # v2.31.0 : référence (version) choisie à l'affectation. None = non fournie
    # (mobile/legacy) → l'affectation reste au niveau sous-ensemble.
    reference_id: int | None = None
    custom_form_values: dict[int, str] = field(default_factory=dict)


@dataclass
class ProductSaveResult:
    """Résultat de ``persist`` — la route formate sa réponse (redirect / JSON)."""

    action: str  # "created" | "updated" | "assigned"
    message: str
    old_snapshot: dict[str, Any] | None
    custom_changed: bool


class ProductSaveService:
    """Règles métier communes aux sauvegardes produit web et mobile."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.quality_controls = QualityControlRepository(db)

    def resolve_stock_transition(
        self,
        *,
        serial: str,
        product_name: str,
        status_value: str,
        emplacement_input: str,
        product_category_id: int | None,
        product_family_id: int | None,
        date_fab_value: str,
        ordre_fabrication_value: str,
        old,
        reference_id: int | None = None,
    ) -> str:
        """Valide une éventuelle mise en stock et renvoie le statut effectif.

        Aligne web et mobile (audit A09). Si l'intention de stock est détectée
        (emplacement ``Stock`` explicitement saisi), vérifie que :
        - tous les contrôles qualité requis sont OK ;
        - la fiche de fin de fabrication a été remplie (statut courant adéquat) ;
        - date et ordre de fabrication sont renseignés.
        Lève ``ProductStockTransitionError`` sinon. Le statut courant (``Produit
        fabriqué``) n'est pas modifié ici : seul l'emplacement passe à ``Stock``.
        """

        wants_stock = emplacement_input == STOCK_LOCATION
        if not wants_stock:
            return status_value

        quality = self.quality_controls.find_by_serial(serial)
        # La référence EFFECTIVE suit la même règle que sous-ensemble/famille :
        # valeur en cours d'affectation si le flux la porte, sinon celle déjà
        # affectée — sans elle, les contrôles bloquants PROPRES à la référence
        # ne comptaient pas dans le verrou de mise en stock.
        if not QualityControlRuleRepository(self.db).product_ready_for_stock_ids(
            product_category_id or (old.sous_ensemble_id if old else None),
            product_family_id or (old.product_family_id if old else None),
            quality,
            product_name,
            reference_id or (old.reference_id if old else None),
        ):
            raise ProductStockTransitionError(
                "Stock refuse : tous les controles qualite doivent etre termines et OK."
            )
        current_status = old.statut if old else ""
        if current_status != FINISHED_MANUFACTURING_STATUS:
            raise ProductStockTransitionError(
                "Stock refuse : la fiche fin de fabrication doit d'abord etre remplie."
            )
        effective_date_fab = date_fab_value or (old.date_fab if old else "")
        effective_order = ordre_fabrication_value or (old.ordre_fabrication if old else "")
        if not effective_date_fab or not effective_order:
            raise ProductStockTransitionError(
                "Stock refuse : date de fabrication et ordre de fabrication sont obligatoires."
            )
        return status_value

    @staticmethod
    def _refuse_change_when_delivered(
        command: ProductSaveCommand, old_snapshot: dict[str, Any]
    ) -> None:
        """Applique la règle de refus à une ``ProductSaveCommand``.

        Simple adaptateur : la règle elle-même (périmètre et message) vit dans
        ``refuse_product_change_when_delivered`` au niveau module, seul endroit
        où elle est écrite — cf. sa docstring. Ce point d'entrée est conservé
        parce que ``persist`` raisonne en commande, pas en champs isolés.
        """
        refuse_product_change_when_delivered(
            serial=command.serial,
            product_name=command.product_name,
            statut=old_snapshot.get("statut"),
        )

    def persist(self, command: ProductSaveCommand) -> ProductSaveResult:
        """Applique le cœur de sauvegarde produit, identique web et mobile (A09).

        Upsert (admin/opérateur) + valeurs de champs personnalisés + journalisation
        (action, réinitialisation QC si le sous-ensemble change). NE commit PAS : la
        transaction est portée par le cas d'usage appelant (``enregistrer_produit``).
        Le parsing d'entrée et le formatage de la réponse restent dans les routes.

        ⚠️ L'upsert utilise ``INSERT … ON DUPLICATE KEY UPDATE`` (dialecte MySQL) :
        à valider en intégration MariaDB/testcontainers (pas exécutable sur SQLite).
        """
        products = ProductRepository(self.db)
        old = products.find_active_by_serial(command.serial)
        old_snapshot = product_dict(old) if old else None

        # --- ANO-4 : intégrité du statut au changement de type produit ---
        # Le remplacement du sous-ensemble d'une série DÉJÀ affectée est décidé
        # ICI, au même endroit que la réinitialisation QC ci-dessous : c'est le
        # seul point par lequel les DEUX canaux (web et API mobile) passent
        # obligatoirement. La garde de mise en stock ``resolve_stock_transition``
        # ne peut pas le faire : elle est appelée DEPUIS les routes, donc AVANT
        # cette méthode, et lit le contrôle qualité *encore valide* — celui que
        # la sauvegarde en cours s'apprête à effacer (recette v1.43.0, ligne E4 :
        # série expédiable avec un QC qui vient d'être invalidé).
        previous_product = old_snapshot.get("produit") if old_snapshot else None
        product_replaced = old_snapshot is not None and product_identity_changed(
            previous_product, command.product_name
        )
        status_value = command.status_value
        emplacement_value = command.emplacement_value
        detached_sheets: list[str] = []
        left_bundles: list[str] = []
        if product_replaced:
            self._refuse_change_when_delivered(command, old_snapshot)
            # Rétrogradation en bloc : le QC est effacé plus bas, le statut et
            # l'emplacement repartent en amont DANS LE MÊME UPSERT (pas de
            # seconde écriture, donc pas de fenêtre où la série serait à la fois
            # sans contrôle et en stock).
            detached_sheets = ManufacturingSheetRepository(self.db).sheet_serials_for_product(
                command.serial
            )
            # LOT H / ANO-7 (D-1, décision PO du 2026-07-29) : la série vient de
            # changer d'identité, elle SORT de son (ses) bundle(s). Sans cela elle
            # sortait du stock individuel (rétrogradée) mais restait dans son colis,
            # donc expédiable par le bundle : la rétrogradation n'était vraie que
            # sur la moitié du chemin. Le BUNDLE SURVIT — jamais supprimé, même
            # devenu vide (un bundle vide cesse simplement d'être proposé à
            # l'expédition, cf. ``BundleRepository.stock_bundles``). La sortie est
            # journalisée plus bas, des DEUX côtés (série et bundle).
            left_bundles = BundleRepository(self.db).remove_product(command.serial)
            status_value = QUALITY_IN_PROGRESS_STATUS
            emplacement_value = ""

        data = {
            "serial": command.serial,
            "produit": command.product_name,
            "sous_ensemble_id": command.product_category_id,
            "reference_id": command.reference_id or None,
            "product_family_id": command.product_family_id or None,
            "statut": status_value,
            "emplacement": emplacement_value,
            "ordre_fabrication": command.ordre_fabrication_value,
            "client": command.client_value,
            "date_fab": command.date_fab_value,
            "commentaire": command.commentaire,
            "updated_by": command.user.username,
            "user_id": command.user.id,
        }
        if command.is_admin:
            products.upsert_admin(data)
            message = "Produit enregistre."
        else:
            products.upsert_operator(data)
            message = "Produit cree / mis a jour par operateur."

        self.db.flush()
        self.db.expire_all()
        new = products.find_active_by_serial(command.serial)

        field_repo = ProductFieldRepository(self.db)
        custom_old, custom_new, custom_changed = (
            field_repo.save_values(new.id, command.custom_form_values, command.user)
            if new
            else ({}, {}, False)
        )

        if old_snapshot and previous_product == UNASSIGNED_PRODUCT:
            action = "assigned"
        else:
            action = "updated" if old_snapshot else "created"
        # Le type produit a changé : l'ancien contrôle qualité n'est plus valable.
        # Condition INCHANGÉE (elle couvre AUSSI la première affectation, où la
        # rétrogradation ci-dessus ne s'applique pas : il n'y a rien à faire
        # retomber, les routes posent déjà « Contrôle qualité en cours »).
        if old_snapshot and previous_product != command.product_name:
            self.quality_controls.reset_for_serial(command.serial, command.user)

        logger = ProductLogger(self.db)
        logger.log(command.user, command.serial, action, old_snapshot, new)
        if product_replaced:
            logger.log(
                command.user,
                command.serial,
                "produit_change_retrograde",
                {
                    "produit": previous_product,
                    "statut": old_snapshot.get("statut"),
                    "emplacement": old_snapshot.get("emplacement"),
                    "fiches_fin_fabrication": detached_sheets,
                    "bundles": left_bundles,
                },
                {
                    "produit": command.product_name,
                    "statut": status_value,
                    "emplacement": None,
                    "controle_qualite": "reinitialise",
                    # LOT H : le colis, lui, reste — c'est la série qui en sort.
                    "bundles": (
                        "serie retiree (bundles conserves)" if left_bundles else "aucun"
                    ),
                    # Aucune clé étrangère ne relie une fiche de fin de fabrication
                    # à une série : la fiche reste intacte, consultable et opposable
                    # pour l'ANCIEN produit — elle cesse simplement de valoir pour
                    # cette série, et son numéro est consigné ici pour la retrouver.
                    "fiches_fin_fabrication": "detachees (conservees, consultables)",
                    "motif": (
                        "Changement de type produit : la serie repart en controle qualite."
                    ),
                },
            )
            # LOT H (D-1) : une entrée PAR BUNDLE, portée par le numéro de BUNDLE
            # — parce que l'enquête part du colis (« la packing list annonçait
            # quatre pièces, il n'y en a plus que trois »), pas de la série qu'on
            # ne connaît justement plus. Même convention que ``bundle_created`` /
            # ``bundle_deleted`` (journal produit indexé sur le numéro de bundle).
            for bundle_serial in left_bundles:
                logger.log(
                    command.user,
                    bundle_serial,
                    "bundle_item_retire",
                    {"serie": command.serial, "produit": previous_product},
                    {
                        "serie": command.serial,
                        "produit": command.product_name,
                        "motif": (
                            "Changement de type produit : la serie a change d'identite, "
                            "elle est sortie du bundle. Le bundle est conserve."
                        ),
                    },
                )
        # Verrouillage affectation : trace explicite d'un changement de sous-ensemble
        # ou de référence sur un produit DÉJÀ affecté (exigence PO — entrée dédiée,
        # filtrable, en plus du diff porté par le log ``updated`` générique).
        if old_snapshot and previous_product != UNASSIGNED_PRODUCT and new:
            old_subset = old_snapshot.get("sous_ensemble_id")
            old_reference = old_snapshot.get("reference_id")
            if old_subset != new.sous_ensemble_id or old_reference != new.reference_id:
                logger.log(
                    command.user,
                    command.serial,
                    "affectation_modifiee",
                    {"sous_ensemble_id": old_subset, "reference_id": old_reference},
                    {"sous_ensemble_id": new.sous_ensemble_id, "reference_id": new.reference_id},
                )
        if custom_changed:
            logger.log(command.user, command.serial, "custom_fields_updated", custom_old, custom_new)
        # Flush final (PAS de commit — SKILL §15/§3.1 : le domaine synchronise ses
        # écritures mais ne décide pas de la transaction). Rend TOUTES les écritures
        # (y compris les journaux ci-dessus) visibles dans la session courante avant
        # que le cas d'usage appelant (``app.application.product.enregistrer_produit``)
        # ne porte le ``commit``. En production (autoflush actif) c'est un no-op ; il
        # garantit la cohérence même quand l'autoflush est désactivé.
        self.db.flush()

        return ProductSaveResult(
            action=action,
            message=message,
            old_snapshot=old_snapshot,
            custom_changed=custom_changed,
        )
