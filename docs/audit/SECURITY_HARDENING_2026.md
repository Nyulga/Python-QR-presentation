# Suivi de durcissement sécurité — 2026

Audit externe reçu le 2026-06-26. Objectif : appliquer **toutes les corrections avant déploiement NAS**.
L'app publique est déjà exposée à Internet → lots 3 et 4 traités en priorité après les P0.

## Ordre d'exécution

| Lot | Priorité | Sujet | Branche | Statut |
|-----|----------|-------|---------|--------|
| 3 | P1 urgent | Rate-limit composite login | `hardening/lot3-login-ratelimit` | ✅ PR en cours |
| 1 | P0 | Isolation secrets par service | `hardening/lot1-secrets` | ✅ PR en cours |
| 2 | P0 | Sauvegardes complètes | `hardening/lot2-backups` | ✅ PR en cours |
| 4 | P1 urgent | QR opaque tokens + Codex APK | `hardening/lot4-qr-opaque` (+ `lot4b-bundle-tokens`) | ✅ 4a produits + 4b bundles ; APK Codex livrée |
| 7 | P2 | Docker hardening + logout POST + CSRF | `hardening/lot7-docker-csrf` | ✅ PR en cours |
| 6 | P2 | CI sécurité (gitleaks, pip-audit…) | `hardening/lot6-ci-security` | ✅ PR en cours |
| 5 | P1 | Script déploiement + ops docs | `hardening/lot5-deploy-script` | ✅ PR en cours |
| 8 | — | Revue finale + rapport | `hardening/lot8-final` | ✅ PR en cours |

---

## LOT 3 — Rate-limit login composite

**Branche :** `hardening/lot3-login-ratelimit`
**Version cible :** v2.25.0

### Problème identifié (audit §8)

Les routes `/login` (web) et `/api/mobile/login` limitaient uniquement la clé `IP+username`.
Un attaquant depuis une IP fixe pouvait sprayer N comptes différents sans jamais déclencher
la limite (credential stuffing).

### Solution retenue

`LoginRateGuard` (`app/core/login_rate_guard.py`) compose deux `RateLimiter` indépendants :

- **Limite globale IP** (`login_ip_attempts_per_window`, défaut 20 / fenêtre) — bloque le spray
- **Limite IP+user** (`login_attempts_per_window`, défaut 5 / fenêtre) — protège chaque compte

Les deux compteurs avancent sans court-circuit (évite que la limite IP masque la limite user).

### Fichiers modifiés

| Fichier | Changement |
|---------|-----------|
| `app/core/login_rate_guard.py` | Nouveau — `LoginRateGuard` (SRP/OCP) |
| `app/core/config.py` | `login_ip_attempts_per_window: int = 20` |
| `app/api/routes/auth.py` | `RateLimiter` → `LoginRateGuard` |
| `app/web/routes/auth.py` | `RateLimiter` → `LoginRateGuard` |
| `tests/test_login_rate_guard.py` | Tests unitaires guard composite |
| `tests/test_login_ratelimit.py` | Tests d'intégration web + mobile |

### Variables d'environnement ajoutées

```dotenv
# Limite globale par IP sur le login (spray multi-comptes).
# Par défaut 20 tentatives par fenêtre (même fenêtre que LOGIN_WINDOW_SECONDS).
APSYS_LOGIN_IP_ATTEMPTS_PER_WINDOW=20
```

### Limites connues

- Rate-limit en mémoire mono-process : ne pas activer plusieurs workers uvicorn sans Redis.
  L'architecture mono-conteneur actuelle (1 worker) n'est pas affectée.

---

## LOT 1 — Isolation secrets par service

**Branche :** `hardening/lot1-secrets`
**Version cible :** v2.25.1

### Problème identifié (audit §6)

`apsys-qr` (service applicatif) lisait `.env` via `env_file: .env`, ce qui lui exposait
`MYSQL_ROOT_PASSWORD` sans aucune raison métier. Violation du principe de moindre privilège.

### Solution retenue — minimal et correcte

| Service | Fichier(s) env | ROOT_PASSWORD visible ? |
|---------|---------------|------------------------|
| `db` | `.env.db` | OUI (bootstrap MariaDB) |
| `apsys-qr` | `.env` (APSYS_* uniquement) | **NON ✓** |
| `apsys-backup` | `.env.backup` (MYSQL_USER/PASS/DB + OFFSITE) | **NON ✓** |
| `migrate` | `.env` + `.env.migrate` | NON (déjà correct) |
| `admin-cli` | `.env` | NON |
| `mirror-migrate` | `.env` | NON |
| `archive-setup/restore` | `.env` + `.env.archive` | NON (déjà correct) |
| `apsys-qr-public` | `.env.public` | NON (déjà correct) |

### Fichiers modifiés

| Fichier | Changement |
|---------|-----------|
| `docker-compose.yml` | `db`: `.env.db` ; `apsys-backup`: `.env.backup` |
| `.env.production.example` | Suppression des `MYSQL_*` + note de renvoi ; + `LOGIN_IP_ATTEMPTS_PER_WINDOW` |
| `.env.db.example` | Nouveau — MYSQL_ROOT_PASSWORD + MYSQL_USER/PASSWORD/DATABASE |
| `.env.backup.example` | Nouveau — MYSQL_USER/PASSWORD/DATABASE + OFFSITE_PATH (sans ROOT) |
| `.gitignore` | Whitelist `.env.db.example` et `.env.backup.example` |

### Actions requises sur le NAS au déploiement

```bash
# Créer .env.db à partir du modèle, renseigner les mêmes valeurs que dans l'ancien .env
cp .env.db.example .env.db
# vim .env.db  ← renseigner ROOT_PASSWORD, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DATABASE

# Créer .env.backup à partir du modèle (même USER/PASSWORD/DATABASE, sans ROOT)
cp .env.backup.example .env.backup
# vim .env.backup  ← renseigner MYSQL_USER, MYSQL_PASSWORD, MYSQL_DATABASE, OFFSITE_PATH

# Retirer MYSQL_* de .env (le texte est déjà nettoyé dans .env.production.example)
# Rebuilder et redémarrer :
docker compose up -d --build
```

---

## LOT 2 — Sauvegardes complètes

**Branche :** `hardening/lot2-backups`
**Version cible :** v2.25.2

### Problème identifié (audit §7)

Le service `apsys-backup` ne dumpait que `$MYSQL_DATABASE` (base principale).
L'archive append-only et le miroir public n'avaient aucune sauvegarde SQL externe.
Aucun manifeste d'intégrité. Compte applicatif utilisé pour le dump (droit excessif).

### Solution retenue

| Élément | Avant | Après |
|---------|-------|-------|
| Bases dumpées | principale seule | principale + archive + miroir (conditionnel) |
| Intégrité | aucune | SHA-256 par session (`manifest-*.sha256`) |
| Compte dump | `apsys_qr_app` (DML) | `apsys_qr_backup` (SELECT seul) |
| Offsite | dump seul | dump + manifest |

### Fichiers modifiés

| Fichier | Changement |
|---------|-----------|
| `docker-compose.yml` | Commande backup enrichie (3 dumps + SHA-256 + rétention étendue) |
| `.env.backup.example` | Ajout variables archive + miroir + compte dédié |
| `database/provisioning/01_create_accounts.sql.example` | Compte `apsys_qr_backup` SELECT-only |
| `docs/database/SQL_PRIVILEGES_MODEL.md` | Ligne `apsys_qr_backup` |
| `docs/database/ARCHIVE_BACKUP.md` | Section dump SQL + procédure restore + SHA-256 |

### Actions requises sur le NAS au déploiement

```bash
# 1. Créer le compte backup dans MariaDB
docker compose run --rm db mariadb -u root -p"$$MYSQL_ROOT_PASSWORD" < \
  database/provisioning/01_create_accounts.sql   # ou juste l'extrait §6

# 2. Compléter .env.backup avec les nouvelles variables
# MYSQL_ARCHIVE_USER=apsys_qr_backup
# MYSQL_ARCHIVE_PASSWORD=<même mot de passe backup>
# MYSQL_ARCHIVE_DATABASE=apsys_qr_archive
# MYSQL_MIRROR_HOST= (laisser vide si pas de miroir configuré)

# 3. Redémarrer le service backup
docker compose up -d apsys-backup
```

---

## LOT 7 — Docker hardening + logout POST/CSRF

**Branche :** `hardening/lot7-docker-csrf`
**Version cible :** v2.25.3

### Problèmes identifiés (audit §2, §4)

- **Logout GET (CSRF)** : déconnexion via lien `<a>` → une page tiers peut déclencher
  une déconnexion (CSRF logout). Risque faible mais attesté dans l'audit.
- **Conteneurs sans cap_drop** : tous les services héritent des Linux capabilities par
  défaut (ex. `CAP_NET_RAW`, `CAP_SETUID`) alors qu'aucune n'est nécessaire.
- **Conteneurs sans `no-new-privileges`** : un binaire `setuid` dans l'image pourrait
  élever les droits du process.
- **Filesystem inscriptible** : en cas de RCE, un attaquant peut écrire des fichiers
  persistants dans le conteneur.

### Solution retenue

| Service | no-new-priv | cap_drop ALL | read_only | tmpfs /tmp |
|---------|:-----------:|:------------:|:---------:|:----------:|
| `db` | ✅ | ❌ (MariaDB caps) | ❌ (data dir) | — |
| `apsys-qr` | ✅ | ✅ | ✅ | ✅ |
| `migrate` | ✅ | ✅ | ✅ | ✅ |
| `admin-cli` | ✅ | ✅ | ✅ | ✅ |
| `mirror-migrate` | ✅ | ✅ | ✅ | ✅ |
| `archive-setup` | ✅ | ✅ | ✅ | ✅ |
| `archive-restore` | ✅ | ✅ | ✅ | ✅ |
| `apsys-backup` | ✅ | ✅ | ✅ | ✅ |

### Fichiers modifiés

| Fichier | Changement |
|---------|-----------|
| `app/web/routes/auth.py` | `@router.get("/logout")` → `@router.post` + `verify_csrf(request, form)` |
| `app/templates/base.html` | `<a href="/logout">` → `<form method="post">` avec `csrf_token` caché |
| `docker-compose.yml` | `security_opt`, `cap_drop`, `read_only`, `tmpfs` sur 8 services |

### Actions requises sur le NAS au déploiement

```bash
# Rebuild et restart (no-new-privileges + cap_drop + read_only activés au runtime)
docker compose up -d --build
```

---

## LOT 5 — Script déploiement NAS + guide ops

**Branche :** `hardening/lot5-deploy-script`
**Version cible :** v2.25.5

### Problème identifié (audit §10)

Aucun processus de déploiement formalisé : risque de déployer un état non validé
(branches de feature, secrets non changés, versions incohérentes).

### Solution retenue

| Élément | Rôle |
|---------|------|
| `scripts/deploy_release.py` | 5 pré-vols bloquants + scan secrets + génération commandes |
| `.env.deploy.example` | Config NAS versionnable (sans IP réelle) |
| `docs/OPS_DEPLOY.md` | Guide complet ops (premier déploiement, update, rollback) |

### Pré-vols du script

| Check | Bloquant |
|-------|----------|
| Branche = `main` | ✅ |
| Répertoire git propre | ✅ |
| Versions cohérentes `pyproject` ↔ `__init__` | ✅ |
| Entrée CHANGELOG pour la version en cours | ✅ |
| `validate_production_config.py` passe | ✅ |
| Scan secrets (IP LAN, `/volume*/`, `CHANGE-ME`) | ⚠ avertissement |

### Fichiers créés

| Fichier | Contenu |
|---------|---------|
| `scripts/deploy_release.py` | Pre-flight + génération commandes SSH/Docker |
| `.env.deploy.example` | Modèle `APSYS_NAS_HOST/USER/DEPLOY_PATH` |
| `docs/OPS_DEPLOY.md` | Guide complet NAS (premier déploiement, update, rollback, troubleshooting) |

### Usage

```bash
# Configurer une seule fois :
cp .env.deploy.example .env.deploy
# vim .env.deploy  ← renseigner l'IP et le chemin NAS réels

# Avant chaque déploiement :
python scripts/deploy_release.py
# → pré-vol + commandes SSH à copier-coller
```

---

## LOT 6 — CI sécurité

**Branche :** `hardening/lot6-ci-security`
**Version cible :** v2.25.4

### Problème identifié (audit §9)

Aucune analyse de sécurité automatisée : secrets, CVE Python, vulnérabilités image,
code dangereux. Un secret accidentellement commité ou une dépendance vulnérable
pouvait passer inaperçu.

### Solution retenue

Nouveau workflow `.github/workflows/security.yml` avec 4 jobs indépendants :

| Job | Outil | Déclencheur bloquant |
|-----|-------|---------------------|
| `gitleaks` | gitleaks-action v2 | Tout secret trouvé dans le diff/historique |
| `pip-audit` | pypa/gh-action-pip-audit | Tout CVE connu sur les deps Python |
| `trivy` | aquasecurity/trivy-action | Vulnérabilité CRITICAL (filesystem scan) |
| `bandit` | bandit 1.7 | Tout finding MEDIUM+ dans `app/` |

### Faux positifs gérés

- **B704 (Markup XSS)** : skip global dans `[tool.bandit]` — `escape()` est toujours
  appelé avant `Markup()` dans `app/core/templating.py`.
- **B608 (SQL injection)** : 5 annotations `# nosec B608` dans `mirror_sync.py` —
  `table_name` issu de constante interne, placeholders SQLAlchemy, `str(int(v))`.

### Fichiers modifiés/créés

| Fichier | Changement |
|---------|-----------|
| `.github/workflows/security.yml` | Nouveau — 4 jobs de sécurité |
| `.trivyignore` | Nouveau — liste d'exceptions CVE (vide = aucune exception) |
| `pyproject.toml` | `bandit[toml]` dans dev deps + `[tool.bandit]` config |
| `app/domain/mirror_sync.py` | 5 annotations `# nosec B608` |

---

## LOT 4 — QR à jeton opaque (anti-énumération)

**Branche :** `hardening/lot4-qr-opaque`
**Version cible :** v2.26.0 (lot 4a)

### Problème identifié

Les URLs QR publiques contenaient le numéro de série en clair
(`/product?sn=AA0002`) : un tiers pouvait incrémenter le numéro et énumérer tout
le catalogue public, sans même posséder les étiquettes physiques.

### Décision PO — cutover dur

Le numéro de série n'est plus la clé d'accès publique. Il reste imprimé sous le
QR et affiché sur la fiche, mais l'URL encode un **jeton opaque** non devinable.
La résolution publique par numéro de série est **fermée (410 Gone)** : les
produits déjà étiquetés doivent être réimprimés (coût assumé).

### Lot 4a — produits (livré)

| Élément | Détail |
|---------|--------|
| Jeton | `secrets.token_urlsafe(10)` (~80 bits, URL-safe) — `app/domain/services/public_token.py` |
| Lien QR | `{mirror}/p/{public_token}` (ex. `https://sav.votre-domaine.fr/p/Xk7Qm2Lp9Rt4`) |
| Schéma principal | `Serial_Number.public_token` UNIQUE + backfill — migration `0002_add_public_token` |
| Schéma miroir | `mirror_public_product_sheets.public_token` — migration miroir `0002` |
| Route publique | `/p/{token}` (résolution par jeton) ; `/product`, `/`, `/lookup` → 410 pour les serials produit |
| Endpoint mobile | `GET /api/mobile/resolve-token` (authentifié) : jeton → serial pour le scanner ouvrier |
| Rétrocompat APK | les anciennes étiquettes `?sn=` restent lisibles côté APK (accès authentifié, pas d'énumération) |

**Tests :** `tests/test_public_token.py` (service), `tests/test_public_token_repository.py`
(résolution), `tests/test_public_app_cutover.py` (410 + route jeton), maj
`tests/test_mirror_sync_run_integration.py` (jeton publié, serial absent de l'URL).

### Lot 4b — bundles (livré, v2.27.0)

Même patron que 4a, appliqué aux bundles (QR Avery J8165) :

| Élément | Détail |
|---------|--------|
| Schéma principal | `bundles.public_token` UNIQUE + backfill — migration `0003_add_bundle_public_token` |
| Schéma miroir | `mirror_public_bundles.public_token` — migration miroir `0003` |
| Création | jeton à la création du bundle (`BundleRepository.create_bundle`) |
| Lien QR | `_bundle_public_url` (web + mobile) → `{mirror}/b/{public_token}` |
| Route publique | `/b/{token}` ; **cutover complet** : `/`, `/lookup`, `/product`, `/bundle` → 410 pour tout `?sn=` |
| Sync miroir | propage `public_token` des bundles |

**Tests :** `tests/test_bundle_public_token.py` (repo), maj `test_public_app_cutover.py`
(route `/b/{token}` + 410 bundle) et `test_mirror_sync_run_integration.py` (jeton bundle publié).

### Reste — APK

- **APK Android (Codex)** : adapter `extractSerial` + appel `resolve-token`
  (produits). Bundles non scannés par l'ouvrier → pas de resolve bundle requis.
  Contrat détaillé dans `CLAUDE_TO_CODEX.md` (gitignoré) + `CANAL_AUDIT_POUR_CODEX.md`.

### Actions requises sur le NAS au déploiement

```bash
docker compose run --rm migrate upgrade          # colonne + backfill (principal)
docker compose run --rm mirror-migrate upgrade   # colonne miroir
docker compose run --rm archive-setup            # réconcilie l'archive (nouvelle colonne)
docker compose up -d --build
# Réimprimer les étiquettes des produits en circulation (QR → /p/{token}).
```

---

## LOT 8 — Revue finale + rapport

**Branche :** `hardening/lot8-final`
**Version cible :** v2.25.6

### Livrable

**`docs/audit/RAPPORT_AUDIT_REPONSE_2026.md`** : réponse formelle à l'audit
2026-06-26, couvrant les 29 findings (A01–A29) avec leur statut, les 7 nouvelles
protections ajoutées, les risques résiduels classés, la checklist de déploiement
complète et les prochaines étapes recommandées.

### Bilan de la campagne

| Lot | Version | Sujet | Statut |
|-----|---------|-------|--------|
| LOT 3 | v2.25.0 | Rate-limit composite login | ✅ |
| LOT 1 | v2.25.1 | Isolation secrets par service | ✅ |
| LOT 2 | v2.25.2 | Sauvegardes complètes 3 bases + SHA-256 | ✅ |
| LOT 7 | v2.25.3 | Docker hardening + logout POST/CSRF | ✅ |
| LOT 6 | v2.25.4 | CI sécurité (gitleaks, pip-audit, trivy, bandit) | ✅ |
| LOT 5 | v2.25.5 | Script déploiement + guide ops | ✅ |
| LOT 4a | v2.26.0 | QR à jeton opaque (produits) | ✅ |
| LOT 4b | v2.27.0 | QR à jeton opaque (bundles) | ✅ |
| LOT 8 | v2.25.6 | Revue finale + rapport | ✅ |
