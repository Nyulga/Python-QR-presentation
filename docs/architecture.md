# Architecture — Python QR (intranet de traçabilité innled)

> Écrit par /ztp-architect le 2026-11-30. Produit existant : ce document **décrit** le code tel
> qu'il est (v1.2.1, commit `6375fad`), il ne propose aucune réécriture. Les règles applicables
> sont dans `AGENTS.local.md` (« Project conventions ») et `.claude/rules/`. Ce fichier remplace
> l'ancien `docs/ARCHITECTURE.md` (dont il reprend tout le contenu) ; voir aussi `SKILL.md`.

## Starting point
Existing codebase — cartographié et imposé. Aucun ADR de stack : les choix structurels sont
antérieurs à ZTP et documentés dans l'historique du dépôt.

## Stack
- **Backend** : Python ≥ 3.11, FastAPI, Jinja2 (pages serveur), SQLAlchemy 2 (`Mapped`), PyMySQL.
- **Base** : MariaDB 11.4 — base principale + base **archive** append-only (triggers), base **miroir** publique, base **portail**, base **Legacy** (37 157 séries Excel).
- **Schéma** : Alembic, 4 arbres (`alembic/versions`, `mirror`, `portal`, `legacy`).
- **Documents** : ReportLab (étiquettes L6008, packing lists, fiches FAB), `qrcode`, `openpyxl` (import Excel).
- **Outils** : uv, ruff, mypy (sous-ensemble strict), pytest + testcontainers (MariaDB), bandit.
- **Mobile** : application Android Kotlin (`mobile-android/`, package `com.apsystech.qrscanner`).
- **Hébergement** : Docker Compose sur NAS Synology, réseau local (`docs/deployment.md`).

## Repo structure
| Dossier | Rôle |
|---|---|
| `app/main.py` | Assemblage de l'app intranet (middlewares, routes, erreurs, boucle de synchro miroir) |
| `app/public_main.py` | App publique isolée : lit **uniquement** la base miroir |
| `app/core/` | Configuration, sécurité, sessions, CSRF, base, `uow.transaction`, rate limit, dates |
| `app/web/routes/` | Pages HTML intranet, un module par domaine |
| `app/api/routes/` | API JSON (mobile Android, site), dont `mobile/` |
| `app/application/<domaine>/` | Cas d'usage (qualite, manufacturing, logistique, serials, settings, rma, portal…) |
| `app/domain/` | `models.py`, `constants.py`, `permissions.py`, règles pures, `services/`, `repositories/`, `labels/` |
| `app/portal_web/` | Portail client (hors périmètre de ce cycle) |
| `app/templates/`, `app/static/` | Vues Jinja2, CSS/JS/PWA |
| `alembic/` | Migrations des 4 bases |
| `scripts/` | Runners de migration, sauvegarde/restauration archive, déploiement |
| `tests/` | Suite pytest, dossier plat (~183 fichiers) |
| `mobile-android/` | Application Android |
| `docs/` | Documentation ; `docs/ai/` = notes locales non versionnées |

## Patterns & conventions
- Couches à sens unique : présentation → application → domaine. Garde-fou testé : `tests/test_architecture_garde_fous.py` (aucun commit dans les routes).
- **Repository** derrière des interfaces `Abstract*Repository` (`app/domain/repositories/base.py`) pour les entités principales ; repositories concrets pour les autres.
- **Cas d'usage** applicatifs nommés par des verbes français, variante `_mobile`, résultat `Resultat*`.
- **Règles pures** de domaine renvoyant un verdict (`shipping_eligibility.py`).
- **Strategy** (`RolePolicy`), **Facade** (routes → services).
- **Journal d'audit** de chaque changement : `ProductLogger` → `logs_produits` (`status_changed`, avant/après).
- **Idempotence** des écritures mobiles rejouables (`execute_idempotent`, clé `Idempotency-Key`).

Écarts connus au modèle dominant (listés, **non corrigés** — refonte exclue par le PRD) :
- Routes qui ouvrent une transaction ou interrogent l'ORM : `app/web/routes/sav.py`, `serial.py`, `product.py:481`, `rma.py:387`, `app/api/routes/settings.py:65-184`.
- Gros modules de routes : `rma.py` (1129 lignes), `settings.py` (704), `product.py` (702).
- Cas d'usage en anglais / classes `*Service` : `app/application/rma/`, `portal/`, `legacy/`.
- Domaine qui importe `app.core` : `mirror_sync.py`, `public_mirror.py`, `services/serial_service.py`, `repositories/user.py`.
- **Doublons web / mobile d'une même règle** : `enregistrer_controles.py` / `enregistrer_controles_mobile.py`, `valider_fiches.py` / `fin_fabrication_mobile.py` — source des défauts des stories s02 et s10.

## Data model
- **Product** (table `Serial_Number`) : série unique, statut, emplacement, jeton public opaque, date et ordre de fabrication, n° de commande. FK vers `ProductFamily`, `Category` (sous-ensemble), `Reference` (→ `CommercialReference`).
- Liés **par numéro de série, sans clé étrangère** : `QualityControl` (une ligne par série), `QualityControlHistory` (append-only), `BundleItem`.
- `QualityControlRule` : points de contrôle par famille, sous-ensemble ou référence.
- `Bundle` 1-n `BundleItem` ; `DeliveryNote` (packing list, instantané figé `rows_json`) 1-n `DeliveryNotePhoto` ; `ManufacturingSheet` (fiche FAB, instantané `rows_json`).
- `SerialGeneration` / `serial_generation_items` (lots générés), `DocumentCounter` (numéros FAB / PL / BDL verrouillés).
- Accès : `User.role` → `roles`, `RolePermission`.
- Journaux : `ProductLog`, `ErrorLog` (+ occurrences), `SecurityEvent`, `UserBugReport`, `IdempotencyKey`.
- Hors périmètre du cycle mais présents : tables RMA, bases miroir / portail / Legacy.

## Integration points
- **Authentification** : cookie de session Starlette, `session_version` pour la révocation ; permissions résolues par `PermissionResolver`. Le mobile utilise la même session + CSRF.
- **API mobile** (`/api/mobile/*`, contrat de l'APK installée) : `POST /login`, `GET /scan/check?sn=`, `POST /scan/save`, `GET /dashboard`, `GET /quality`, `POST /quality/save`, résolution de jeton QR (`/resolve-token`), fin de fabrication, logistique, lots (`mobile_batch`). Même logique métier que le web.
- **Miroir public** : `MirrorSyncService` (boucle 24 h dans `main.py` + bouton Réglages) pousse les séries expédiées et en aval vers la base miroir lue par `public_main.py`.
- **Portail client**, **Legacy**, **hub d'intégrations** (`app/integrations/`, dormant) : hors périmètre.
- **Sauvegarde** : service `apsys-backup` (5 dumps quotidiens + SHA-256 + copie offsite), `archive-setup` / `archive-restore`.

## Target environment
Serveur : conteneurs Docker sur NAS Synology, intranet en réseau local (port 8000), jamais exposé
sur Internet. Clients : navigateur des postes du réseau local, application Android en atelier.
Vérification d'un écran : navigateur intégré sur la stack Docker locale (`deploy-local.ps1`).
Environnements et déploiement : `docs/deployment.md`.

## Design / UX
Pas de design system ZTP pour l'instant (`Design source: —`). Les stories de ce cycle corrigent
des règles et des messages sur des écrans **existants** ; aucune ne crée de nouvel écran, sauf
s08 (page de mesure), qui se dérive des listes existantes de l'intranet. Parcours clés :
fin de fabrication (web + scan Android) → génération des séries et planche L6008 → contrôle
qualité par référence (web + mobile) → stock / bundle → packing list → expédié.
