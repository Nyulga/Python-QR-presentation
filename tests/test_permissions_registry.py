"""Tests du registre canonique des permissions (``app.domain.permissions``).

Garde-fous purs (aucune base) : cohérence interne du vocabulaire, absence de
doublon, complétude vs la liste de la mission.
"""

from __future__ import annotations

from app.domain import permissions as perms

# Liste attendue (fiche mission §3) — figée : toute évolution du vocabulaire doit
# être un choix conscient reflété ici.
_EXPECTED_KEYS = frozenset(
    {
        "scan.utiliser",
        "produits.consulter",
        "produits.creer",
        "produits.modifier",
        "produits.corbeille",
        # Corbeille à granularité fine (lot 1.42.0) : la suppression de MASSE
        # (préfixe / catégorie) et le vidage DÉFINITIF sortent de
        # ``produits.corbeille`` — et surtout de ``series.generer``, qui gardait
        # jusqu'ici les sept actions de l'écran. Aucun rôle ne les reçoit au seed.
        "produits.corbeille_masse",
        "produits.purger",
        "produits.importer",
        "produits.exporter",
        "series.generer",
        "series.exporter",
        "qc.effectuer",
        "qc.administrer",
        "fabrication.valider",
        "logistique.expedier",
        "logistique.administrer",
        "facturation.gerer",
        "referentiel.gerer",
        "reglages.modifier",
        "reglages.systeme",
        "libelles.editer",
        "utilisateurs.gerer",
        "roles.gerer",
        "journal.consulter",
        "portail.administrer",
        "mobile.acces",
        "legacy.consulter",
        "legacy.administrer",
        # Lot « signaler et corriger une ligne Legacy » : UNE permission nouvelle,
        # accordée à AUCUN rôle au seed (le superadmin l'a par code, le PO la
        # distribue depuis /admin/roles). Volontairement distincte de
        # ``legacy.administrer``, qui est le droit de détruire un jeu de données
        # entier — pas celui de corriger une cellule.
        "legacy.corriger",
        # Mission SAV / RMA, lot S1 (migration 0024) — les 15 clés du domaine.
        "rma.view",
        "rma.create",
        "rma.edit",
        "rma.assign",
        "rma.transition",
        "rma.receive",
        "rma.diagnose",
        "rma.close",
        "rma.cancel",
        "rma.reopen",
        "rma.view_internal_comments",
        "rma.add_comments",
        "rma.manage_attachments",
        "rma.print_label",
        "rma.export",
    }
)


def test_all_permissions_matches_mission_list():
    assert perms.ALL_PERMISSIONS == _EXPECTED_KEYS
    assert len(perms.ALL_PERMISSIONS) == 44


def test_no_duplicate_permission_keys():
    keys = [permission.key for permission in perms.ALL_PERMISSIONS_ORDERED]
    assert len(keys) == len(set(keys)), "clé de permission dupliquée"


def test_every_permission_has_a_french_label():
    for permission in perms.ALL_PERMISSIONS_ORDERED:
        assert permission.label.strip(), f"libellé vide pour {permission.key}"
        assert perms.permission_label(permission.key) == permission.label


def test_grouping_covers_all_permissions_without_overlap():
    grouped: list[str] = [
        permission.key
        for group in perms.PERMISSIONS_BY_DOMAIN.values()
        for permission in group
    ]
    assert set(grouped) == perms.ALL_PERMISSIONS
    assert len(grouped) == len(perms.ALL_PERMISSIONS), "une permission apparaît dans 2 domaines"


def test_is_known_permission():
    assert perms.is_known_permission("produits.creer")
    assert not perms.is_known_permission("produits.inconnu")
    assert not perms.is_known_permission("")


def test_permission_label_falls_back_to_key():
    assert perms.permission_label("cle.absente") == "cle.absente"
