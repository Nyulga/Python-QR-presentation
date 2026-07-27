"""Constantes metier partagees."""

import unicodedata

UNASSIGNED_PRODUCT = "Numéro de série non affecté"
UNASSIGNED_STATUS = "Non affecte"
# Libellés métier (v2.23.x) : ces valeurs sont STOCKEES en base
# (Serial_Number.statut / .emplacement) et comparees en dur par l'app mobile
# Android. Tout changement de valeur exige un backfill DB (NAS + miroir public)
# ET une release mobile. Voir database/backfill_statuts_v2_23_0.sql.
FINISHED_MANUFACTURING_STATUS = "Produit fabriqué"
MANUFACTURING_SHEET_STATUS = "Fiche de fin de fab"
QUALITY_IN_PROGRESS_STATUS = "Contrôle qualité en cours"
NON_CONFORMING_STATUS = "Non conforme"
# Statut d'expédition : pose en plus de l'emplacement "Client" quand un produit
# est expedie (logistique / bundle). Avant v2.23.x l'expedition ne touchait que
# l'emplacement (ancienne valeur "Expedie"), pas le statut.
SHIPPED_STATUS = "Expédié"
# Statut SAV (service après-vente) : cible du retour/SAV depuis l'écran de scan
# (addendum C4). Déjà présent dans ADMIN_STATUSES/OPERATOR_STATUSES ci-dessous ;
# nommé ici pour éviter le littéral dans le batch de transition de statut.
SAV_STATUS = "SAV"
# --- Éligibilité au miroir public (v1.32.0) ---
# Périmètre des produits copiés au miroir public : « Expédié et tous les statuts
# d'aval ». Décision PO du 2026-07-24 : depuis la refonte de l'accès public
# (v1.31.0), TOUTE série présente au miroir est résoluble publiquement (recherche
# par n° de série → /p/{token}). Or une série en cours de fabrication ne doit PAS
# être exposée avant l'expédition. Règle mnémotechnique : *le miroir ne contient
# que le parc sorti d'usine, et un produit sorti d'usine n'en sort plus jamais* —
# un passage en SAV/Réparé/Réformé NE retire PAS la fiche (le QR collé sur la
# machine du client doit toujours répondre). Tout statut amont d'« Expédié »
# (Non affecte, Contrôle qualité en cours, Fiche de fin de fab, Produit fabriqué,
# Non conforme, Contrôle OK, À vérifier, Stock…) reste PRIVÉ : jamais copié.
PUBLIC_MIRROR_STATUSES: tuple[str, ...] = (
    SHIPPED_STATUS,  # "Expédié"
    "Vendu",
    "Installé",
    SAV_STATUS,  # "SAV"
    "Réparé",
    "Réformé",
)
# --- Emplacements (axe distinct du statut) ---
# "Stock" : produit fini entre en stock (apres validation de la fiche de fin de
# fab). "Client" : produit expedie (anciennement emplacement "Expedie").
STOCK_LOCATION = "Stock"
SHIPPED_LOCATION = "Client"
# Alias retro-compatible : avant v2.23.x une seule constante "Stock" servait a la
# fois de statut final ET d'emplacement. Le statut final est desormais
# FINISHED_MANUFACTURING_STATUS ; "Stock" n'est plus qu'un emplacement.
STOCK_STATUS = STOCK_LOCATION
MISSING_ARTICLE_CHOICE = "Article non cree"
MISSING_ARTICLE_SENTINEL = "__missing_article__"

# Prefixe du numero de serie d'une fiche de fin de fabrication persistee.
MANUFACTURING_SHEET_SERIAL_PREFIX = "FAB"

# Prefixe du numero d'une packing list persistee (expedition logistique).
# v1.41.0 : "BL" -> "PL" (renommage bon de livraison -> packing list). Le
# ``counter_key`` stocke en base est independant du prefixe (cf.
# ``document_counter``), donc le compteur CONTINUE : apres BL000007 vient
# PL000008. Les documents deja emis gardent leur numero BL.
DELIVERY_NOTE_SERIAL_PREFIX = "PL"

# Prefixe du numero de serie d'un bundle logistique (regroupement de produits).
BUNDLE_SERIAL_PREFIX = "BDL"

# RBAC (mission « rôles personnalisables ») : les GUARDS de routes ne comparent
# plus ces tuples — ils sont passés aux permissions (Lot R2), et l'affichage web
# (menus, badges, boutons) est passé au helper ``user_can`` (Lot R4). Usages
# restants, tous VOULUS tels quels :
#   - ``RolePolicy.is_admin`` + ``api/routes/users.py`` (validation du rôle côté
#     API mobile) : décision R-Q2 — l'APK 1.1.2 reste sur les 3 rôles système,
#     un rôle personnalisé a l'UI opérateur sur mobile (bascule aux permissions
#     = chantier mobile 1.2 / contrat C4) ;
#   - ``shortcuts.py`` / ``layout.py`` (``MODULE_REQUIRED_ROLES``) : surfaces
#     DORMANTES (aucun appelant runtime hors tests, socle conservé sur décision
#     PO — mission code mort) ; à aligner sur les permissions le jour où la
#     personnalisation de layout est réactivée.
# Ne PAS les réintroduire dans un guard de route ni dans un template web.
ADMIN_ROLES = ("superadmin", "admin")
SCAN_ROLES = ("superadmin", "admin", "operateur")

ADMIN_STATUSES = (
    UNASSIGNED_STATUS,
    QUALITY_IN_PROGRESS_STATUS,
    MANUFACTURING_SHEET_STATUS,
    FINISHED_MANUFACTURING_STATUS,
    NON_CONFORMING_STATUS,
    SHIPPED_STATUS,
    "Vendu",
    "Installé",
    "SAV",
    "Réparé",
    "Réformé",
)
OPERATOR_STATUSES = (
    UNASSIGNED_STATUS,
    QUALITY_IN_PROGRESS_STATUS,
    MANUFACTURING_SHEET_STATUS,
    FINISHED_MANUFACTURING_STATUS,
    NON_CONFORMING_STATUS,
    SHIPPED_STATUS,
    "Contrôle OK",
    "À vérifier",
    "SAV",
    "Réparé",
)

QUALITY_PENDING = "en_attente"
QUALITY_OK = "ok"
QUALITY_KO = "ko"

QUALITY_RESULT_LABELS = {
    QUALITY_PENDING: "A controler",
    QUALITY_OK: "Controle OK",
    QUALITY_KO: "Non conforme",
}


def normalized_choice(value: object) -> str:
    raw = str(value or "").strip().lower()
    return "".join(
        char
        for char in unicodedata.normalize("NFKD", raw)
        if not unicodedata.combining(char)
    )


def is_missing_article_choice(value: object) -> bool:
    normalized = normalized_choice(value)
    return (
        normalized == MISSING_ARTICLE_SENTINEL
        or normalized.startswith("article non cr")
        or normalized.startswith("sous-ensemble non cr")
    )
