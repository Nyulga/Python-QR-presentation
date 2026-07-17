# Annexe R2 — Table route → permission (bascule des guards)

> Produite par le Lot R2 (bascule des guards vers les permissions). Sert de base à
> la **matrice de non-régression du Lot R5** : pour chaque route, le rôle système
> qui y avait accès avant la mission doit obtenir exactement le même statut après.
>
> Principe de non-régression garanti au niveau **tier** : une garde `SCAN_ROLES`
> devient une permission détenue par `operateur` (donc aussi `admin`) ; une garde
> `ADMIN_ROLES` devient une permission détenue par `admin` mais pas `operateur` ;
> une garde `("superadmin",)` devient une permission détenue par aucun rôle seedé
> (le superadmin passe par code). Rappel D5 : `produits.importer` et
> `legacy.administrer` ne sont accordées à aucun rôle seedé.

## Routes web (`app/web/routes`)

| Fichier | Route(s) | Ancien tuple | Permission |
|---|---|---|---|
| admin.py | /admin, /admin/quick-view, /dashboard, /admin/save | SCAN | `scan.utiliser` |
| facturation.py | /facturation (get/post) | ADMIN | `facturation.gerer` |
| legacy_admin.py | /legacy/admin… | superadmin | `legacy.administrer` |
| legacy_consult.py | /legacy (consultation) | SCAN | `legacy.consulter` |
| logistique.py | logistique / BL (majorité) | SCAN | `logistique.expedier` |
| logistique.py | suppressions (2 routes) | ADMIN | `logistique.administrer` |
| logs.py | /admin/bugs… (13 routes) | superadmin | `journal.consulter` |
| manufacturing.py | fin de fab (majorité) | SCAN | `scan.utiliser` |
| manufacturing.py | suppression fiche | ADMIN | `fabrication.valider` |
| portal_admin.py | /admin/portal… | superadmin | `portail.administrer` |
| product.py | /products, /products/history, /products/columns | SCAN | `produits.consulter` |
| product.py | /products/export, /products/print | ADMIN | `produits.exporter` |
| product.py | /products/trash | ADMIN | `produits.corbeille` |
| product.py | /alerts/product/resolve, /products/attributes | ADMIN | `produits.modifier` |
| product.py | /products/create (dynamique) | SCAN si n° / ADMIN sinon | `scan.utiliser` (n° scanné) / `produits.creer` (création libre) |
| quality.py | QC (majorité) | SCAN | `qc.effectuer` |
| quality.py | règles QC | ADMIN | `qc.administrer` |
| referentiel.py | catalogue (familles/sous-ens./réf./classes) | ADMIN | `referentiel.gerer` |
| referentiel.py | **import catalogue** (2 routes) | superadmin | `produits.importer` (D5, superadmin-only) |
| security_events.py | /admin/security-events… (4) | superadmin | `journal.consulter` |
| serial.py | génération / gestion séries | ADMIN | `series.generer` |
| settings.py | home-message, public-sheet, nameplate, clients | ADMIN | `reglages.modifier` |
| settings.py | interface, product-fields, mirror-sync, public-base-url | superadmin | `reglages.systeme` |
| settings.py | quality-controls (5 routes) | ADMIN | `qc.administrer` |
| settings.py | /quality-controls/{id}/procedure.pdf | SCAN (3 rôles) | `qc.effectuer` |
| shortcuts.py | /raccourcis… | SCAN | `scan.utiliser` |
| user_bug_reports.py | /admin/bug-reports… (5) | superadmin | `journal.consulter` |
| users.py | /admin/users… | superadmin | `utilisateurs.gerer` |

## Routes API mobile (`app/api/routes`)

| Fichier | Route(s) | Ancien tuple | Permission |
|---|---|---|---|
| auth.py | POST /mobile/login | 3 rôles en dur | `mobile.acces` (**fix critique**) |
| auth.py | GET /mobile/me | SCAN (défaut) | `mobile.acces` |
| product.py | /admin-scan, /mobile/scan/check, /mobile/scan/save, /mobile/csv/import | SCAN (défaut) | `scan.utiliser` |
| product.py | /mobile/product/save | SCAN | `scan.utiliser` |
| product.py | /mobile/products, /mobile/product/history | SCAN | `produits.consulter` |
| product.py | /mobile/product/trash | ADMIN | `produits.corbeille` |
| quality.py | /mobile/quality… (3) | SCAN | `qc.effectuer` |
| serial.py | /mobile/serials… (6) | ADMIN | `series.generer` |
| settings.py | /ui-text, /ui-text/visibility | ADMIN | `libelles.editer` |
| settings.py | table-column-layout, page-layout (6) | SCAN (défaut) | *authentifié seul* (préférences perso) |
| users.py | /mobile/users, /mobile/users/save | superadmin | `utilisateurs.gerer` |
| users.py | /mobile/password | SCAN (défaut) | *authentifié seul* (mot de passe perso) |
| mobile/dashboard.py | /mobile/dashboard, /mobile/resolve-token | SCAN | `scan.utiliser` |
| mobile/logistique.py | /mobile/logistique…, /mobile/ship, bundle, photos (5) | SCAN | `logistique.expedier` |
| mobile/manufacturing.py | /mobile/manufacturing… (4) | SCAN | `scan.utiliser` |

## Hors guards (comparaisons de rôles migrées)

| Emplacement | Avant | Après |
|---|---|---|
| `api/auth.py` login | `role in (3 rôles)` | `mobile.acces` |
| `domain/repositories/serial.py` `find_for_export` | `role in (superadmin, admin)` OU créateur | `can_export_any` (résolu de `series.generer` par l'appelant) OU créateur |
| `application/qualite/enregistrer_controles_mobile.py` (renommage) | `role in ADMIN_ROLES` | `produits.modifier` (résolveur) |

## Reporté au Lot R4 (affichage) — NON migré ici

- `core/templating.py` `inline_ui_edit_enabled` (drapeau d'affichage de l'édition
  inline) — la sécurité de l'écriture est déjà portée par `/ui-text` →
  `libelles.editer` ; le drapeau d'affichage passera à `user_can` au R4.
- `domain/services/role_policy.py` `RolePolicy.is_admin` (tuile mobile / statuts).
- ~15 `is_admin` de contexte template (menus, badges) dans les routes.
- `shortcuts.py` / `layout.py` : visibilité des raccourcis et modules.

## Reporté au Lot R3

- `web/routes/users.py` et `api/routes/users.py` : validation du rôle choisi à la
  création d'un utilisateur (`role in SCAN_ROLES`) → sélecteur de rôle dynamique.

## Point à valider par le coordinateur

- `api/product.py` `/mobile/csv/import` était `SCAN_ROLES` (les 3 rôles système) et
  N'est PAS nommé par la consigne D5 (qui vise `referentiel.py` + `legacy_admin.py`).
  Choix **non-régressif** retenu : `scan.utiliser` (les 3 rôles système gardent
  l'accès). Si le PO/coordinateur veut aligner TOUTES les surfaces d'import sur
  superadmin-only, basculer vers `produits.importer` (ce serait un durcissement,
  donc une régression volontaire pour admin/opérateur — à acter).
