"""Registre canonique des permissions métier (RBAC — mission « rôles personnalisables »).

Rôle du fichier :
  Source de vérité UNIQUE du vocabulaire des permissions de l'application. Une
  permission est une **capacité métier** (ex. « expédier en logistique »), pas une
  route : plusieurs routes peuvent partager la même permission. Ce registre sert :
  - au résolveur de permissions (``PermissionResolver``) pour rejeter toute clé
    inconnue (jamais d'accès accordé sur une permission non déclarée) ;
  - à l'UI d'administration des rôles (Lot R3) pour afficher les cases à cocher
    groupées par domaine avec des libellés français ;
  - au câblage des guards (Lot R2) et des menus (Lot R4).

Couche architecturale : domaine (aucune dépendance framework / ORM / SQL).

Invariants :
  - le rôle ``superadmin`` détient TOUTES les permissions par construction (il ne
    figure jamais dans une table de permissions ; cf. ``PermissionResolver``) ;
  - ajouter une permission ici ne l'accorde à personne : l'attribution aux rôles
    est une donnée (table ``role_permissions``), semée pour les 3 rôles système
    par la migration ``0021`` à iso-comportement de l'existant.

Fichiers liés : ``app/domain/services/permission_resolver.py`` (résolution),
``alembic/versions/0021_roles_permissions.py`` (schéma + seed).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Permission:
    """Une capacité métier atomique.

    ``key`` : identifiant stable stocké en base (``role_permissions.permission``)
    et comparé par le résolveur — ne jamais le renommer sans migration de données.
    ``label`` : libellé français affiché dans l'UI d'administration des rôles.
    """

    key: str
    label: str


# Permissions groupées par DOMAINE métier (ordre = ordre d'affichage dans l'UI R3).
# Le libellé de clé du dictionnaire est le titre de section (français) ; la valeur
# est la liste ordonnée des permissions du domaine. Cette structure est l'unique
# endroit où une permission est déclarée.
PERMISSIONS_BY_DOMAIN: dict[str, tuple[Permission, ...]] = {
    "Produits": (
        Permission("scan.utiliser", "Scanner et utiliser l'accueil"),
        Permission("produits.consulter", "Consulter les fiches produit"),
        Permission("produits.creer", "Créer un produit (sans numéro de série)"),
        Permission("produits.modifier", "Modifier / renommer un produit"),
        Permission("produits.corbeille", "Mettre un produit à la corbeille"),
        # Corbeille à granularité fine (1.42.0). Avant ce lot, les SEPT actions de
        # ``/serials/action`` — y compris la suppression définitive — étaient
        # gardées par ``series.generer`` : le droit de GÉNÉRER des numéros
        # commandait le droit de les DÉTRUIRE. Trois niveaux désormais :
        #   - ``produits.corbeille`` : ciblé (un numéro, une plage) + restauration ;
        #   - ``produits.corbeille_masse`` : préfixe / catégorie, les deux seules
        #     actions capables de vider un catalogue entier sur une faute de frappe ;
        #   - ``produits.purger`` : la seule action IRRÉVERSIBLE de l'écran.
        # Les deux nouvelles ne sont accordées à AUCUN rôle au seed (décision PO) :
        # le superadmin les a par code, et le PO les distribue depuis /admin/roles.
        Permission(
            "produits.corbeille_masse",
            "Mettre à la corbeille en masse (par préfixe ou catégorie)",
        ),
        Permission("produits.purger", "Vider définitivement la corbeille (irréversible)"),
        Permission("produits.importer", "Importer des produits (catalogue)"),
        Permission("produits.exporter", "Exporter des produits"),
    ),
    "Séries": (
        Permission("series.generer", "Générer des numéros de série"),
        Permission("series.exporter", "Exporter les générations de séries"),
    ),
    "Qualité": (
        Permission("qc.effectuer", "Effectuer un contrôle qualité"),
        Permission("qc.administrer", "Gérer les règles de contrôle qualité"),
    ),
    "Fabrication": (
        Permission("fabrication.valider", "Valider une fiche de fin de fabrication"),
    ),
    "Logistique": (
        Permission("logistique.expedier", "Préparer et expédier (packing lists)"),
        Permission("logistique.administrer", "Supprimer des éléments logistiques"),
    ),
    "Facturation": (
        Permission("facturation.gerer", "Gérer la facturation"),
    ),
    "Référentiel": (
        Permission("referentiel.gerer", "Gérer le référentiel (familles, sous-ensembles, références)"),
    ),
    "Réglages": (
        Permission("reglages.modifier", "Modifier les réglages généraux"),
        Permission("reglages.systeme", "Modifier les réglages système (miroir public…)"),
        Permission("libelles.editer", "Éditer les libellés en ligne"),
    ),
    "Administration": (
        Permission("utilisateurs.gerer", "Gérer les utilisateurs"),
        Permission("roles.gerer", "Gérer les rôles et permissions"),
        Permission("journal.consulter", "Consulter le journal des bugs / observabilité"),
        Permission("portail.administrer", "Administrer le portail client"),
    ),
    "Mobile": (
        Permission("mobile.acces", "Se connecter à l'application mobile"),
    ),
    "Legacy": (
        Permission("legacy.consulter", "Consulter la base Legacy"),
        Permission("legacy.administrer", "Administrer la base Legacy"),
        # Lot « signaler et corriger une ligne Legacy ». UNE seule permission
        # nouvelle : corriger une ligne et traiter la file des signalements sont
        # la même responsabilité métier. Volontairement DISTINCTE de
        # ``legacy.administrer`` (= importer / supprimer un jeu de données
        # ENTIER) : corriger une cellule et détruire un classeur ne se confient
        # pas aux mêmes personnes.
        #
        # Accordée à AUCUN rôle au seed (même règle que la corbeille en 1.42.0) :
        # le superadmin la détient par code, le PO la distribue depuis
        # /admin/roles. C'est lui qui décide qui peut faire diverger la base du
        # classeur d'origine.
        Permission("legacy.corriger", "Corriger une ligne Legacy et traiter les signalements"),
    ),
    # Mission SAV / RMA (lot S1). Vocabulaire ANGLAIS ``rma.*`` — contrairement
    # aux familles historiques, francophones — parce qu'il calque les valeurs
    # techniques du domaine RMA (statuts, transitions), elles-mêmes anglaises et
    # figées. Granularité volontairement fine : le PO veut pouvoir confier la
    # RÉCEPTION et le DIAGNOSTIC à l'atelier sans lui ouvrir la clôture, la
    # réouverture ni l'export. Les guards seront câblés en S2/S3 : déclarer une
    # permission ici ne l'accorde à personne (l'attribution est une donnée).
    "SAV / RMA": (
        Permission("rma.view", "Consulter les dossiers SAV"),
        Permission("rma.create", "Créer un dossier SAV"),
        Permission("rma.edit", "Modifier un dossier SAV"),
        Permission("rma.assign", "Affecter un dossier SAV à un utilisateur"),
        Permission("rma.transition", "Changer le statut d'un dossier SAV"),
        Permission("rma.receive", "Réceptionner les produits d'un dossier SAV"),
        Permission("rma.diagnose", "Diagnostiquer et réparer (SAV)"),
        Permission("rma.close", "Clôturer un dossier SAV"),
        Permission("rma.cancel", "Annuler un dossier SAV"),
        Permission("rma.reopen", "Rouvrir un dossier SAV clôturé"),
        Permission("rma.view_internal_comments", "Voir les commentaires internes (SAV)"),
        Permission("rma.add_comments", "Ajouter un commentaire à un dossier SAV"),
        Permission("rma.manage_attachments", "Gérer les pièces jointes d'un dossier SAV"),
        Permission("rma.print_label", "Imprimer l'étiquette d'un dossier SAV"),
        Permission("rma.export", "Exporter les dossiers SAV"),
    ),
}

# Toutes les permissions connues, dans l'ordre de déclaration (utile pour l'UI et
# les tests). Dérivé de ``PERMISSIONS_BY_DOMAIN`` — ne pas maintenir en double.
ALL_PERMISSIONS_ORDERED: tuple[Permission, ...] = tuple(
    permission
    for permissions in PERMISSIONS_BY_DOMAIN.values()
    for permission in permissions
)

# Ensemble des clés valides — la référence pour valider toute permission demandée.
ALL_PERMISSIONS: frozenset[str] = frozenset(
    permission.key for permission in ALL_PERMISSIONS_ORDERED
)

# Table clé → libellé (affichage, journaux lisibles).
PERMISSION_LABELS: dict[str, str] = {
    permission.key: permission.label for permission in ALL_PERMISSIONS_ORDERED
}


# Permissions accordées par DÉFAUT aux 3 rôles système — reproduction exacte de la
# cartographie d'origine (ex-``SCAN_ROLES``/``ADMIN_ROLES``) et du seed de la
# migration 0021. ``superadmin`` n'a AUCUNE ligne : il détient tout par code (le
# résolveur le court-circuite). Sert de source unique pour amorcer les bases de
# test (create_all ne rejoue pas la migration) et, plus tard, une éventuelle
# réinitialisation aux valeurs par défaut. Toute évolution ici doit rester
# cohérente avec la migration 0021 (verrouillé par les tests).
_OPERATEUR_DEFAULT_PERMISSIONS: frozenset[str] = frozenset(
    {
        "scan.utiliser",
        "produits.consulter",
        "qc.effectuer",
        "logistique.expedier",
        "mobile.acces",
        "legacy.consulter",
        # SAV / RMA (migration 0024) : l'atelier consulte, réceptionne,
        # diagnostique et commente — mais ne crée pas, ne clôture pas, n'annule
        # pas et ne voit pas les commentaires internes. Aucun changement de
        # droits VISIBLE au déploiement : ces permissions ne gardent encore
        # aucune surface (socle dormant, les guards arrivent en S2/S3).
        "rma.view",
        "rma.receive",
        "rma.diagnose",
        "rma.add_comments",
    }
)
_ADMIN_DEFAULT_PERMISSIONS: frozenset[str] = _OPERATEUR_DEFAULT_PERMISSIONS | frozenset(
    {
        "produits.creer",
        "produits.modifier",
        "produits.corbeille",
        "produits.exporter",
        "series.generer",
        "series.exporter",
        "qc.administrer",
        "fabrication.valider",
        "logistique.administrer",
        "facturation.gerer",
        "referentiel.gerer",
        "reglages.modifier",
        "libelles.editer",
        # SAV / RMA : admin obtient TOUT le domaine SAUF ``rma.reopen``.
        # Rouvrir un dossier clôturé est une décision rare qui défait une
        # clôture signée : réservée au superadmin par défaut (il l'a par code),
        # et délégable à un rôle donné depuis l'UI d'administration des rôles
        # sans toucher au code.
        "rma.create",
        "rma.edit",
        "rma.assign",
        "rma.transition",
        "rma.close",
        "rma.cancel",
        "rma.view_internal_comments",
        "rma.manage_attachments",
        "rma.print_label",
        "rma.export",
    }
)
SYSTEM_ROLE_DEFAULT_PERMISSIONS: dict[str, frozenset[str]] = {
    "superadmin": frozenset(),  # toutes par code — aucune ligne en base
    "admin": _ADMIN_DEFAULT_PERMISSIONS,
    "operateur": _OPERATEUR_DEFAULT_PERMISSIONS,
}


def is_known_permission(permission: str) -> bool:
    """Indique si ``permission`` est une clé déclarée dans le registre.

    Toute clé absente doit entraîner un REFUS d'accès (jamais un accès par
    défaut) : c'est le garde-fou contre une faute de frappe dans un guard.
    """

    return permission in ALL_PERMISSIONS


def permission_label(permission: str) -> str:
    """Libellé français d'une permission (ou la clé brute si inconnue)."""

    return PERMISSION_LABELS.get(permission, permission)
