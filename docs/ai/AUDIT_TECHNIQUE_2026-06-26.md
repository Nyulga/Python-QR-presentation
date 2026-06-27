# RAPPORT D'AUDIT TECHNIQUE — APPLICATION APSYS QR v2.4.0

**Date :** 2026-06-26
**Branche auditée :** `main` — commit `61a349f`
**Auditeur :** Claude Code (automatisé, non destructif)
**Nature :** Lecture seule — aucun fichier applicatif modifié

---

## TABLE DES MATIÈRES

1. [Résumé exécutif](#1-résumé-exécutif)
2. [Cartographie de l'architecture](#2-cartographie-de-larchitecture)
3. [Tableau complet des anomalies](#3-tableau-complet-des-anomalies)
4. [Détail des problèmes critiques et élevés](#4-détail-des-problèmes-critiques-et-élevés)
5. [Audit de sécurité complet](#5-audit-de-sécurité-complet)
6. [Audit des données et migrations](#6-audit-des-données-et-migrations)
7. [Audit frontend et UX](#7-audit-frontend-et-ux)
8. [Audit Docker et exploitation](#8-audit-docker-et-exploitation)
9. [Audit des tests](#9-audit-des-tests)
10. [Feuille de route de correction](#10-feuille-de-route-de-correction)
11. [Annexe — Glossaire des efforts](#annexe--glossaire-des-efforts)

---

## 1. RÉSUMÉ EXÉCUTIF

### État général

L'application APSYS QR est un intranet métier Python/FastAPI de maturité intermédiaire, en phase de consolidation active. Le code révèle un effort réel de sécurisation et une architecture backend globalement saine. La séparation intranet/miroir public est bien pensée. Plusieurs risques concrets nécessitent correction avant toute extension du périmètre d'utilisation.

### Points solides

- Hachage **Argon2id** (65 536 KB mémoire, t=3, p=2) + fallback bcrypt `$2y$` pour comptes historiques
- Protection **CSRF** sur tous les formulaires POST (web et API JSON)
- Middleware réseau `PrivateNetworkMiddleware` : restriction par liste blanche d'IP
- En-têtes de sécurité cohérents : CSP, X-Frame-Options, nosniff, Referrer-Policy
- Traçabilité `ProductLog` sur la majorité des mutations produit
- Invalidation de session via `session_version` à chaque changement de mot de passe
- Soft-delete avec `deleted_at` — pas de suppression physique accidentelle
- Rate limiting sur login, SAV et API publique
- Architecture en couches claire : routes → services → repositories → modèles
- Container Docker exécuté en utilisateur non-root (`apsys`)
- Port MariaDB non exposé externalement

### Risques principaux

1. **Validation MIME** par Content-Type déclaré uniquement — pas de vérification magic bytes sur les uploads d'assets publics
2. **Export CSV sans limite** — `export_rows()` charge toute la base en RAM
3. **Tests SQLite vs MariaDB** — la logique d'upsert centrale (`INSERT ... ON DUPLICATE KEY UPDATE`) n'est jamais exécutée dans les tests
4. **`MirrorSyncService`** — God class de 1 200+ lignes mélangeant sync, DDL, assets, SAV email
5. **Alembic non opérationnel** — une seule revision baseline vide, tout le DDL est en scripts SQL manuels non versionnés
6. **Aucune sauvegarde automatique** de MariaDB documentée ou configurée
7. **Port 8080** exposé dans le Dockerfile mais jamais mappé dans docker-compose

### Niveau de risque global

> **Moyen** — acceptable pour intranet privé derrière reverse proxy, corrections requises avant extension publique.

### Priorités immédiates

| Urgence | Action |
|---------|--------|
| **P0** | Corriger la validation MIME des uploads ; limiter `export_rows()` |
| **P1** | Mettre en place la sauvegarde MariaDB ; corriger les tests SQLite ; email SAV ; port Docker 8080 |

---

## 2. CARTOGRAPHIE DE L'ARCHITECTURE

### Structure des répertoires

```
app/
  main.py               # FastAPI intranet — point d'entrée (208 L)
  public_main.py        # FastAPI miroir public — app séparée (244 L)
  core/                 # Transversal : config, DB, auth, sécurité, logging, middleware, rate limit
  domain/
    models.py           # Modèles SQLAlchemy — 16 tables (436 L)
    services.py         # Services métier (SerialService, ProductImportService, CsvParser, RolePolicy) (606 L)
    mirror_sync.py      # ⚠️ GOD CLASS — Sync miroir + DDL inline + assets publics (1 217 L)
    public_mirror.py    # Lecture base miroir (public)
    constants.py        # Constantes métier
    labels/             # Génération étiquettes PDF — 6 fichiers spécialisés
    repositories/       # 14 fichiers repositories
  web/routes/           # 14 fichiers de routes HTML (admin, auth, product, quality, logistique…)
  api/routes/           # 5 fichiers de routes API JSON (mobile + scan)
  templates/            # Jinja2 — 70+ fichiers HTML
  static/               # CSS (14 fichiers), JS (8 fichiers), fonts, icons, labels
database/               # 17 scripts SQL (schema_mysql_v32.sql + 16 scripts upgrade_*.sql)
alembic/                # 1 seule revision baseline vide
tests/                  # 10 fichiers de tests (SQLite in-memory)
mobile-android/         # App Android Kotlin (repo intégré)
```

### Flux principaux

```
Navigateur / Mobile
  → [HTTPS + Reverse Proxy NAS]
    → Uvicorn port 8000 (1 worker)
      → PrivateNetworkMiddleware   (liste blanche IP)
      → SessionMiddleware           (cookie chiffré itsdangerous)
      → SecurityHeadersMiddleware   (CSP, X-Frame-Options…)
      → Routes web (HTML Jinja2) ou Routes API (JSON)
        → Vérification CSRF + Auth
        → Services (règles métier)
        → Repositories
        → SQLAlchemy → MariaDB (port non exposé)

App publique (port 8081)
  → [HTTPS + Reverse Proxy]
  → RateLimiter
  → Base miroir (READ ONLY)

Intranet → MirrorSyncService → Base miroir (écriture 1×/jour)
```

### Tables MariaDB (16+)

| Table | Rôle |
|-------|------|
| `users` | Comptes + rôles + session_version |
| `Serial_Number` | Produits (table principale) |
| `product_families` | Familles de produits |
| `sous_ensemble_produit` | Sous-ensembles / catégories |
| `product_custom_fields` | Champs personnalisés |
| `product_custom_field_values` | Valeurs des champs personnalisés |
| `controles_qualite` | Contrôle qualité (1 par numéro de série) |
| `quality_control_rules` | Règles QC par famille/sous-ensemble |
| `logs_produits` | Journal de traçabilité |
| `app_settings` | Paramètres applicatifs (clé/valeur) |
| `user_dashboard_layouts` | Layouts personnalisés par utilisateur |
| `serial_generations` | Générations de numéros de série |
| `serial_generation_items` | Numéros générés |
| `bundles` | Bundles logistiques |
| `bundle_items` | Produits d'un bundle |
| `demandes_sav` | Demandes SAV publiques |
| `product_alerts` | Alertes article manquant |
| `cms_contents` | Contenus CMS intranet |
| `cms_media` | Médias CMS (stockage binaire en DB) |
| `error_logs` | Journal des bugs applicatifs |

### Fichiers critiques et zones fragiles

| Fichier | Taille | Risque principal |
|---------|--------|-----------------|
| `app/domain/mirror_sync.py` | 1 217 L | God class, DDL inline, SQL brut, assets |
| `app/domain/repositories/product.py` | 1 495 L | Borderline God repository |
| `app/web/routes/admin.py` | 311 L | Logique dupliquée avec l'API mobile |
| `app/api/routes/product.py` | 455 L | Duplication avec admin.py |
| `app/domain/services.py` | 606 L | Acceptable mais croît |

---

## 3. TABLEAU COMPLET DES ANOMALIES

| ID | Domaine | Gravité | Fichier / zone | Problème | Correctif recommandé | Effort | Priorité |
|----|---------|---------|----------------|----------|----------------------|--------|----------|
| A01 | Sécurité | **Élevée** | `mirror_sync.py:856` | Validation MIME par Content-Type déclaré uniquement — pas de magic bytes | Vérifier les magic bytes du fichier avant acceptation | M | **P0** |
| A02 | Performance | **Élevée** | `repositories/product.py:export_rows()` | Export CSV sans limite SQL — charge toute la base en RAM | Streaming par lots de 1 000 lignes ou limite configurable | S | **P0** |
| A03 | Tests | **Élevée** | `tests/conftest.py` + tous les repositories | SQLite ne supporte pas `INSERT … ON DUPLICATE KEY UPDATE` — les upserts centraux ne sont jamais testés | Tests d'intégration sur MariaDB (testcontainers en CI) | L | P1 |
| A04 | Architecture | **Élevée** | `domain/mirror_sync.py` | God class 1 200+ lignes : sync, DDL inline, assets, SAV email — ingérable | Découper en `MirrorSyncService`, `PublicAssetService`, `MirrorDDLManager` | L | P2 |
| A05 | Déploiement | **Élevée** | `Dockerfile:25` | `EXPOSE 8080` présent mais non mappé dans docker-compose — port fantôme | Supprimer `EXPOSE 8080` ou mapper avec l'app publique | XS | P1 |
| A06 | Données | **Élevée** | `models.py:Product.date_fab` | `date_fab VARCHAR(50)` — pas de type DATE — pas de contrainte de format au niveau DB | Migrer vers `DATE NULL` + Alembic | M | P2 |
| A07 | Infrastructure | **Élevée** | `docker-compose.yml` | Aucune sauvegarde automatique de MariaDB — volume `app-backups` vide | Script `mysqldump` planifié quotidien dans docker-compose | M | P1 |
| A08 | Rate limiting | Moyenne | `core/rate_limit.py` | Rate limiter en mémoire (`threading.RLock`) — ne fonctionne pas avec `--workers > 1` | Documenter `--workers 1` obligatoire OU migrer vers Redis | S | P1 |
| A09 | Architecture | Moyenne | `web/routes/admin.py` + `api/routes/product.py` | Logique de sauvegarde produit dupliquée sur ~200 lignes entre les deux fichiers | Extraire `ProductSaveService` commun | L | P2 |
| A10 | Sécurité | Moyenne | `api/routes/product.py:64` `/api/product` | Sans auth si `public_qr_enabled=True` + `require_authentication=False` — fuite serial/produit/statut | Désactiver par défaut (déjà `false` dans `.env.example` ✓) + documenter | XS | P1 |
| A11 | Alembic | Moyenne | `alembic/versions/0001_baseline_v32.py` | Alembic présent mais inopérant — 16 scripts SQL manuels non versionnés | Écrire les révisions Alembic pour chaque script `upgrade_*.sql` | L | P2 |
| A12 | Données | Moyenne | `models.py:ProductCustomFieldValue` | Pas de `UniqueConstraint(product_id, field_id)` déclaré dans le modèle SQLAlchemy | Ajouter `UniqueConstraint("product_id", "field_id")` | XS | P1 |
| A13 | Performance | Moyenne | `repositories/product.py:quality_candidates()` | Charge `limit × 2` lignes puis filtre en Python | Déplacer le filtre métier dans la requête SQL | S | P2 |
| A14 | Sécurité | Moyenne | `web/routes/sav.py:76` | Validation email par `"@" not in email` — trop permissive | Utiliser `email-validator` (déjà dans les dépendances) | XS | P1 |
| A15 | Sécurité | Moyenne | `mirror_sync.py:_ensure_public_assets_table()` | DDL inline (`CREATE TABLE IF NOT EXISTS`, `ALTER TABLE`) dans le code applicatif synchrone | Gérer le DDL miroir via des migrations au démarrage | M | P2 |
| A16 | Architecture | Moyenne | `repositories/product.py` | `upsert_admin` et `upsert_operator` quasi-identiques (~50 lignes chacun) | Fusionner en `_upsert_product(data, is_admin)` | S | P2 |
| A17 | Tests | Moyenne | `tests/` | Aucun test de permission, escalade de rôle, CSRF bypass, mirror sync, bundles, SAV, QC workflow, export | Voir top 20 section 9 | L | P1 |
| A18 | Database | Moyenne | `database/schema_mysql_v32.sql` | Index manquants sur `Serial_Number.emplacement` et `Serial_Number.updated_by` | Ajouter les index via Alembic | XS | P2 |
| A19 | Architecture | Moyenne | `mirror_sync.py` + `services.py` | `build_serial_url` défini deux fois — duplication silencieuse | Utiliser exclusivement `services.build_serial_url` | XS | P2 |
| A20 | Sécurité | Faible | `main.py:147` `/health` | Version applicative exposée sans authentification sur `/health` | Supprimer `version` de la réponse ou protéger l'endpoint | XS | P3 |
| A21 | Sécurité | Faible | `core/auth.py` + `web/routes/auth.py` | Timing side-channel sur le login (hachage uniquement si user existe) → énumération usernames | Appeler `password_context.dummy_verify()` quand le user est absent | S | P2 |
| A22 | Infrastructure | Faible | `docker-compose.yml` | `mariadb:11.4` non épinglé au patch — mise à jour automatique non maîtrisée | Épingler à `mariadb:11.4.X` | XS | P2 |
| A23 | Infrastructure | Faible | `docker-compose.public.yml` | Pas de healthcheck pour le conteneur public | Copier le healthcheck de l'app intranet | XS | P2 |
| A24 | Performance | Faible | `main.py:_mirror_sync_loop()` | Synchronisation miroir uniquement 1×/jour — délai jusqu'à 24h après modification | Rendre la fréquence configurable via `APSYS_MIRROR_SYNC_INTERVAL_HOURS` | S | P3 |
| A25 | Frontend | Faible | `static/css/legacy/compatibility.css` | Fichier CSS de compatibilité sans audit de couverture — dead code probable | Vérifier l'utilisation, supprimer si inutile | S | P3 |
| A26 | Traçabilité | Faible | `web/routes/users.py` | Suppression et réinitialisation de mot de passe d'un compte ne sont pas loguées | Ajouter logs `user_deleted` / `user_password_reset` | XS | P2 |
| A27 | Données | Faible | `models.py:QualityControl` | `serial` UNIQUE → un seul enregistrement QC par numéro — réinitialisation écrase l'historique | Documenter ce choix ou ajouter une table `quality_control_history` | M | P3 |
| A28 | Sécurité | Amélioration | `core/middleware.py` | CSP : `style-src 'self' 'unsafe-inline'` réduit la protection XSS | Externaliser les styles inline vers des fichiers CSS | L | P3 |
| A29 | Performance | Amélioration | `static/` | Pas de bundler, pas de minification — 8 fichiers JS + 14 fichiers CSS chargés séparément | Évaluer Rollup/esbuild pour le build de production | L | P3 |

---

## 4. DÉTAIL DES PROBLÈMES CRITIQUES ET ÉLEVÉS

### A01 — Validation MIME par Content-Type déclaré seulement *(P0)*

**Emplacement :** `app/domain/mirror_sync.py` ligne ~856 — méthode `_validate_public_asset_file`

**Code actuel :**
```python
content_type = str(file_payload.get("content_type") or "").split(";")[0].strip().lower()
if content_type not in config["allowed_content_types"]:
    return False, f"Type de fichier refuse pour {config['label']}."
```

**Problème :** Le Content-Type est fourni par le client HTTP. N'importe qui peut déclarer `image/jpeg` pour un fichier HTML ou PHP. Le contenu réel du fichier n'est jamais inspecté.

**Scénario d'attaque :** Un administrateur malveillant (ou un compte admin compromis) uploade un fichier HTML déguisé en image JPEG. Ce fichier est stocké dans la base miroir publique et servi via `/public-assets/{family_id}/{key}`. Si le Content-Type de service est mal configuré, le navigateur peut interpréter le HTML → XSS stocké côté public.

**Correctif complet :**
```python
MAGIC_BYTES: dict[bytes, str] = {
    b"\xff\xd8\xff": "image/jpeg",
    b"\x89PNG\r\n\x1a\n": "image/png",
    b"RIFF": "image/webp",
    b"GIF87a": "image/gif",
    b"GIF89a": "image/gif",
    b"%PDF-": "application/pdf",
    b"\x1aE\xdf\xa3": "video/webm",
}

def _sniff_content_type(content: bytes) -> str | None:
    for magic, mime in MAGIC_BYTES.items():
        if content[:len(magic)] == magic:
            return mime
    return None

def _validate_public_asset_file(self, key: str, file_payload: dict) -> tuple[bool, str]:
    config = self.PUBLIC_ASSETS[key]
    content = file_payload.get("content") or b""
    declared_ct = str(file_payload.get("content_type") or "").split(";")[0].strip().lower()
    sniffed_ct = _sniff_content_type(content)
    if sniffed_ct is None or sniffed_ct != declared_ct:
        return False, f"Type de fichier refuse pour {config['label']} (magic bytes invalides)."
    if declared_ct not in config["allowed_content_types"]:
        return False, f"Type de fichier refuse pour {config['label']}."
    if len(content) > int(config["max_bytes"]):
        return False, f"Fichier trop volumineux pour {config['label']}."
    return True, ""
```

**Test de validation :** Uploader un fichier HTML avec `Content-Type: image/jpeg` → doit être rejeté avec "magic bytes invalides".

---

### A02 — Export CSV sans limite *(P0)*

**Emplacement :** `app/domain/repositories/product.py` — méthode `export_rows`

**Code actuel :**
```python
def export_rows(self, include_trash: bool = False, only_unassigned: bool = False) -> list[dict]:
    rows = self.db.execute(
        select(...).where(*criteria).order_by(Product.id.asc())
        # ← PAS DE .limit()
    ).all()
```

**Problème :** Sur une base de 50 000+ produits, chaque export charge toute la table en RAM. Sur un NAS Synology avec 512 Mo de RAM allouée au container, cela peut provoquer un OOM + indisponibilité.

**Correctif — streaming par lots :**
```python
def export_rows_iter(
    self,
    include_trash: bool = False,
    only_unassigned: bool = False,
    batch_size: int = 1000,
):
    """Générateur : exporte par lots de 1 000 lignes pour éviter l'OOM."""
    offset = 0
    while True:
        batch = self.db.execute(
            select(...).where(*criteria).order_by(Product.id.asc())
            .limit(batch_size).offset(offset)
        ).all()
        if not batch:
            break
        for row in batch:
            yield {...}
        offset += batch_size
```

Côté route, utiliser `StreamingResponse` FastAPI avec un générateur CSV.

---

### A03 — Tests SQLite vs MariaDB *(P1)*

**Emplacement :** `tests/conftest.py` + toutes les méthodes `upsert_*` dans les repositories

**Problème :**
```python
# Dans repositories/product.py
stmt = mysql_insert(Product).values(...)
stmt = stmt.on_duplicate_key_update(...)  # ← DIALECTE MYSQL UNIQUEMENT

# Dans tests/conftest.py
engine = create_engine("sqlite://", ...)  # ← SQLITE : lève OperationalError silencieuse
```

Les tests passent mais la logique `upsert_admin`, `upsert_operator`, `save_values` (champs personnalisés) n'est **jamais** exécutée en CI.

**Correctif :**
```python
# tests/conftest_mariadb.py
import pytest
from testcontainers.mysql import MySqlContainer

@pytest.fixture(scope="session")
def mariadb_engine():
    with MySqlContainer("mariadb:11.4") as db:
        url = db.get_connection_url()
        engine = create_engine(url.replace("mysql://", "mysql+pymysql://"))
        Base.metadata.create_all(engine)
        yield engine
```

---

### A04 — MirrorSyncService : God Class 1 200+ lignes *(P2)*

**Emplacement :** `app/domain/mirror_sync.py` — toutes responsabilités mélangées

**Responsabilités actuelles dans un seul fichier :**
- Sync des produits vers le miroir (`_sync_public_product_sheets`)
- Sync des bundles (`_sync_public_bundles`)
- DDL des tables miroir inline (`CREATE TABLE IF NOT EXISTS`, `ALTER TABLE ADD COLUMN`)
- Gestion des assets publics (upload, validation, stockage en DB miroir)
- Construction des URLs QR
- Envoi d'emails SAV (référencé)

**Décomposition recommandée :**
```
domain/
  sync/
    __init__.py
    product_sync.py      # _sync_public_product_sheets, _sync_public_bundles
    asset_service.py     # save_public_assets, public_asset_statuses, _validate_public_asset_file
    ddl_manager.py       # _ensure_public_assets_table, _ensure_public_product_sheet_columns
    mirror_sync.py       # Orchestrateur léger — run(), run_configured()
```

---

### A05 — Port 8080 fantôme dans le Dockerfile *(P1)*

**Emplacement :** `Dockerfile` ligne 25

**Code actuel :**
```dockerfile
EXPOSE 8000 8080
```

**Problème :** Le port 8080 n'est mappé nulle part dans `docker-compose.yml`. Son apparition dans `EXPOSE` est trompeuse et peut induire des erreurs de configuration réseau.

**Correctif :** Remplacer par `EXPOSE 8000` uniquement, ou si l'app publique doit y tourner, documenter le mapping explicite.

---

### A07 — Aucune sauvegarde automatique de MariaDB *(P1)*

**Emplacement :** `docker-compose.yml` — volume `app-backups` déclaré mais vide

**Correctif : ajouter un service de sauvegarde dans `docker-compose.yml` :**
```yaml
apsys-backup:
  image: mariadb:11.4
  container_name: apsys-qr-backup
  restart: unless-stopped
  env_file: .env
  depends_on:
    db:
      condition: service_healthy
  volumes:
    - app-backups:/backups
  command: >
    sh -c "while true; do
      sleep 86400 &&
      mysqldump
        -h db
        -u \"$$MYSQL_USER\"
        -p\"$$MYSQL_PASSWORD\"
        \"$$MYSQL_DATABASE\"
        | gzip > /backups/apsys-$$(date +%Y%m%d-%H%M).sql.gz &&
      find /backups -name '*.sql.gz' -mtime +7 -delete &&
      echo \"Backup OK $$(date)\";
    done"
```

Ce service effectue un dump quotidien compressé et conserve 7 jours d'historique.

---

### A14 — Validation email SAV trop permissive *(P1)*

**Emplacement :** `app/web/routes/sav.py:76`

**Code actuel :**
```python
if "@" not in email or "." not in email:
    raise HTTPException(status_code=400, detail="Adresse email invalide.")
```

**Problème :** `"test@"` passe cette validation. La dépendance `email-validator` est déjà installée.

**Correctif :**
```python
from email_validator import validate_email, EmailNotValidError

try:
    validate_email(email, check_deliverability=False)
except EmailNotValidError:
    raise HTTPException(status_code=400, detail="Adresse email invalide.")
```

---

### A26 — Absences de logs sur les actions utilisateurs critiques *(P2)*

**Emplacement :** `app/web/routes/users.py`

**Problème :** Les opérations `users_delete` (ligne 132) et `users_reset_password` (ligne 104) ne laissent aucune trace dans les logs applicatifs. En cas d'incident de sécurité, il est impossible de retrouver qui a supprimé ou réinitialisé quel compte.

**Correctif :** Ajouter des appels `ProductLogger` (ou un `UserLogger` dédié) sur ces deux opérations :
```python
# Dans users_delete, après db.commit()
logger.log(user.id, deleted_username, "user_deleted", None,
           {"deleted_by": user.username}, ip_address=client_ip)

# Dans users_reset_password, après db.commit()
logger.log(user.id, target.username, "user_password_reset", None,
           {"reset_by": user.username}, ip_address=client_ip)
```

---

## 5. AUDIT DE SÉCURITÉ COMPLET

### Authentification ✅ Solide

- Argon2id avec paramètres forts (65 536 KB, t=3, p=2) + fallback bcrypt `$2y$`
- Vérification `secrets.compare_digest` pour le CSRF (protection timing-attack)
- `session_version` incrémenté à chaque changement de mot de passe → invalidation immédiate de toutes les sessions existantes
- Rate limiting login : 5 tentatives / 5 min par IP + username
- Rotation de session après authentification (effacement + recréation du cookie)

**Risque mineur (A21) :** Absence de `dummy_verify()` quand le user est inexistant → timing side-channel permettant d'énumérer les usernames valides. Faible risque en intranet privé.

### Gestion des permissions ✅ Correcte

- Rôles `superadmin`, `admin`, `operateur` vérifiés côté backend sur **chaque** route
- Gestion des utilisateurs réservée au `superadmin` uniquement
- Impossible de supprimer le dernier superadmin (protection contre le lock-out)
- Impossible de réinitialiser le mot de passe d'un autre superadmin
- `require_web_user(request, db, ADMIN_ROLES)` appelé systématiquement sur toutes les routes admin

### Protection CSRF ✅ Solide

- Token CSRF dans la session Starlette, vérifié par `secrets.compare_digest`
- Pour l'API mobile : acceptation via JSON body (`csrf_token`) ou header `X-CSRF-Token`
- Régénération du token CSRF à chaque authentification

### Injection SQL ✅ Protégé

- Utilisation exclusive de SQLAlchemy ORM avec requêtes paramétrées
- Les rares requêtes SQL brutes dans `mirror_sync.py` utilisent des paramètres nommés (`:param`)
- Les ids numériques en SQL brut sont convertis par `int(value)` avant injection

### Sécurité des cookies

- `same_site="lax"` ✅
- `https_only` conditionnel sur `APSYS_SECURE_COOKIES` et `APSYS_ENV=production`
  - **⚠️ À activer impérativement en production**
- `session_cookie="apsys_session"` (pas de nom par défaut qui expose le framework)

### En-têtes de sécurité ✅

| En-tête | Valeur | État |
|---------|--------|------|
| `X-Content-Type-Options` | `nosniff` | ✅ |
| `X-Frame-Options` | `DENY` | ✅ |
| `Referrer-Policy` | `same-origin` | ✅ |
| `Content-Security-Policy` | `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; ...` | ⚠️ `unsafe-inline` |
| `Strict-Transport-Security` | Conditionnel `APSYS_ENABLE_HSTS` | ⚠️ À activer en prod |

### Validation des entrées ✅ Présente

- Numéros de série : `SERIAL_RE = re.compile(r"^[A-Z0-9][A-Z0-9 _/\-]{0,99}$")` — vérification systématique
- CSV : limite 1 Mo configurable + détection BOM + sanitisation (CSV injection)
- Fichiers uploadés : validation Content-Type ⚠️ (voir A01)
- Redirections : `safe_redirect_target()` bloque les URLs absolues et les protocoles externes
- Formulaires SAV : honeypot anti-bot + rate limit + validation longueur
- Email SAV : validation trop permissive (A14)

### Exposition des routes

- `/docs` et `/redoc` désactivés en production ✅
- `/health` révèle la version applicative (A20)
- `/api/product` accessible sans auth selon config (A10)

### Logs et secrets

- Logs redactés via `_redact_str()` — supprime automatiquement passwords, tokens, CSRF, session
- `APSYS_LOG_SQL=false` par défaut — l'écho SQL (qui peut tracer des valeurs) est opt-in
- Tracebacks d'erreur persistés dans `error_logs` — à vérifier qu'aucune donnée métier sensible n'y apparaît

### Résumé des risques sécurité

| Catégorie | État | Priorité |
|-----------|------|----------|
| Hachage mots de passe | ✅ Argon2id | — |
| CSRF | ✅ Solide | — |
| Permissions | ✅ Correctes | — |
| Injection SQL | ✅ Protégé | — |
| Validation MIME uploads | ❌ Magic bytes manquants | **P0** |
| Rate limiting (multi-workers) | ⚠️ Mémoire seulement | P1 |
| HTTPS + cookies sécurisés | ⚠️ À activer en prod | P1 |
| HSTS | ⚠️ À activer en prod | P1 |
| Enumération usernames | ⚠️ Timing side-channel | P2 |
| Version exposée `/health` | ⚠️ Info disclosure | P3 |

---

## 6. AUDIT DES DONNÉES ET MIGRATIONS

### Unicité des numéros de série ✅ Garantie au niveau DB

```sql
UNIQUE KEY uq_serial_number_serial (serial)  -- database/schema_mysql_v32.sql
```

La contrainte existe bien en MariaDB. La génération Python ne pose pas de verrou préventif mais la DB rejette les doublons → rollback automatique.

**Risque de concurrence faible :** Deux utilisateurs cliquant simultanément sur "Générer" pourraient obtenir le même numéro calculé en Python. La contrainte UNIQUE rejette le second INSERT → erreur utilisateur, pas de corruption.

### Index présents

- `idx_serial_number_produit`, `idx_serial_number_statut`, `idx_serial_number_deleted_at`
- `idx_serial_number_created_at`, `idx_serial_number_product_family_id`, `idx_serial_number_sous_ensemble_id`
- `idx_serial_number_created/updated_by_user_id`

### Index manquants *(A18)*

```sql
-- À ajouter via migration Alembic
KEY idx_serial_number_emplacement (emplacement),  -- utilisé dans stock_list, count_stock
KEY idx_serial_number_updated_by (updated_by)      -- utilisé dans les recherches
```

### État des migrations : critique *(A11)*

| État | Constat |
|------|---------|
| Alembic | Présent mais inopérant — baseline vide, `alembic upgrade head` ne fait rien |
| Scripts SQL | 16 fichiers `upgrade_*.sql` non versionnés par Alembic |
| Rollback | Aucun outillage de rollback — retour arrière impossible automatiquement |
| État production | Inconnu — quels scripts ont été appliqués ? |

**Recommandation :** Écrire une révision Alembic pour chaque script existant (ordre chronologique). Utiliser `alembic stamp head` sur les bases déjà à jour.

### Colonnes et contraintes

| Problème | Table | Gravité |
|----------|-------|---------|
| `date_fab VARCHAR(50)` — pas de type DATE | `Serial_Number` | Élevée (A06) |
| `UniqueConstraint(product_id, field_id)` absent dans le modèle SQLAlchemy | `product_custom_field_values` | Moyenne (A12) |
| `QualityControl.serial` UNIQUE → 1 seul enregistrement QC par numéro | `controles_qualite` | Faible (A27) |

### Suppressions

- **Soft-delete** via `deleted_at` sur les produits ✅
- `empty_trash()` supprime physiquement — opération destructive sans confirmation supplémentaire au niveau DB
- Suppression d'un utilisateur : comportement cascade via `ON DELETE SET NULL` — les logs, produits et QC conservent l'historique ✅

---

## 7. AUDIT FRONTEND ET UX

### Architecture CSS

```
static/css/
  tokens.css          # Variables CSS (design tokens)
  reset.css           # Reset navigateur
  app.css             # Styles globaux
  shell.css           # Shell applicatif (sidebar, header)
  components.css      # Composants réutilisables
  responsive.css      # Media queries
  mobile-nav.css      # Navigation mobile
  fonts.css           # Déclarations @font-face
  legacy/
    compatibility.css # ⚠️ Dead code probable (A25)
  pages/
    admin.css, products.css, quality.css, logistics.css,
    dashboard.css, login.css, settings.css, cms.css, public.css
```

### Fichiers JavaScript (8 — sans bundler)

| Fichier | Rôle |
|---------|------|
| `app.js` | Comportements globaux |
| `master-detail.js` | Panneau maître/détail |
| `logistique-rail.js` | Rail d'actions logistique |
| `app-customizer.js` | Personnalisation des layouts |
| `cms-editor.js` | Éditeur CMS intranet |
| `mobile-nav.js` | Navigation mobile |
| `rules-save-bar.js` | Barre de sauvegarde des règles QC |
| `sync-mapping.js` | Configuration synchronisation miroir |

Pas de bundler, pas de minification, pas de linting JS. Performance acceptable pour un intranet (faible audience).

### Service Worker (PWA)

- `sw.js` présent → cache des assets statiques
- Les mises à jour d'assets peuvent ne pas être immédiatement visibles (cache navigateur)
- Recommandation : inclure un mécanisme de version dans les noms de fichiers statiques lors des déploiements

### Points UX à vérifier manuellement

- État vide des tableaux (aucun produit, aucun résultat de recherche)
- Affichage des textes longs (numéros de série longs, commentaires, noms de produit)
- Comportement mobile sur les tableaux larges (débordement horizontal)
- Messages d'erreur : tous les formulaires renvoient un message intelligible

### Architecture recommandée — Personnalisation utilisateur

La table `UserDashboardLayout` et le `TableColumnLayoutRepository` existants montrent que l'architecture de préférences est déjà amorcée et fonctionne bien. Pour étendre :

**Table `user_preferences` à créer :**
```sql
CREATE TABLE user_preferences (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id INT UNSIGNED NOT NULL,
  pref_key VARCHAR(120) NOT NULL,   -- ex: "ui.label.serial", "shortcuts.dashboard.items"
  pref_value TEXT,                   -- JSON ou valeur simple
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_user_pref (user_id, pref_key),
  CONSTRAINT fk_user_preferences_user_id
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

**Règles architecturales :**

1. **Jamais de permission dans les préférences** — les permissions restent dans `users.role`
2. La valeur par défaut vit dans le code (fallback), pas en DB — pas de `INSERT` systématique
3. Un `UserPreferenceRepository` avec `get(user_id, key, default)` et `set(user_id, key, value)`
4. Les préférences sont injectées dans le contexte Jinja2 via `render()` existant
5. Endpoint API `/api/preferences` sécurisé par CSRF + auth pour la mise à jour AJAX

---

## 8. AUDIT DOCKER ET EXPLOITATION

### État détaillé du déploiement

| Point de contrôle | État | Note |
|-------------------|------|------|
| Utilisateur non-root dans container | ✅ `apsys` | |
| MariaDB non exposé externalement | ✅ | Aucun `ports:` sur le service db |
| Healthcheck MariaDB | ✅ `mariadb-admin ping` | 20 retries, 60s start_period |
| Healthcheck app intranet | ✅ Python HTTP | 5 retries |
| `depends_on: condition: service_healthy` | ✅ | App attend MariaDB |
| Restart policy | ✅ `unless-stopped` | |
| Logs persistés | ✅ Volume `app-logs` | Rotation 5×5 Mo |
| Secrets dans `.env` hors git | ✅ | `.gitignore` correct |
| Adminer / phpMyAdmin | ✅ Absent | Bonne pratique |
| **Sauvegarde automatique MariaDB** | ❌ Absente | **Critique** |
| Healthcheck app publique | ❌ Absent | À ajouter |
| Image MariaDB épinglée au patch | ⚠️ `mariadb:11.4` seulement | Risque breaking change |
| Port 8080 exposé inutilement | ⚠️ `Dockerfile` | Voir A05 |

### Configuration requise en production

Variables `.env` à vérifier impérativement :

```bash
APSYS_ENV=production                  # Désactive /docs et /redoc
APSYS_SECURE_COOKIES=true             # Cookie session HTTPS uniquement
APSYS_ENABLE_HSTS=true                # En-tête HSTS
APSYS_REQUIRE_AUTHENTICATION=true     # Login obligatoire
APSYS_PUBLIC_QR_ENABLED=false         # Désactiver si non souhaité
APSYS_PUBLIC_SAV_ENABLED=false        # Idem
APSYS_ALLOWED_HOSTS=your-host,localhost
APSYS_ALLOWED_NETWORKS=127.0.0.1/32,::1/128,192.168.X.X/24
```

### Procédure de rollback recommandée

```bash
# 1. Arrêter l'application
docker compose down

# 2. Restaurer la sauvegarde MariaDB
docker run --rm \
  -v apsys-qr-db-data:/var/lib/mysql \
  -v /path/to/backup:/backup \
  mariadb:11.4 \
  sh -c "mariadbd --user=mysql & sleep 5 && \
    gunzip < /backup/apsys-YYYYMMDD.sql.gz | \
    mysql -u root -p\$MYSQL_ROOT_PASSWORD \$MYSQL_DATABASE"

# 3. Revenir à la version précédente
git checkout <tag-version-précédente>
docker compose up -d --build
```

---

## 9. AUDIT DES TESTS

### Couverture actuelle

| Fichier de test | Ce qui est couvert |
|-----------------|--------------------|
| `test_security.py` | Fonctions unitaires : CSV sanitisation, validation serial, password strength |
| `test_config.py` | Chargement `Settings`, variables d'environnement |
| `test_serial_service.py` | `SerialService.split_start()`, `build_range()` |
| `test_services.py` | `CsvParser`, `ProductImportService` (SQLite) |
| `test_repositories.py` | `ProductRepository`, `CategoryRepository` (SQLite — upserts non testés) |
| `test_uow.py` | Unit of work, transaction, rollback |
| `test_api_auth.py` | Login, logout, changement de mot de passe |
| `test_api_product.py` | Routes API scan et sauvegarde produit |
| `test_web_smoke.py` | Tests fumée routes HTML |
| `test_labels_geometry.py` | Géométrie étiquettes L6008 |

### Top 20 des tests à créer en priorité

**Sécurité et permissions :**
1. Un `operateur` ne peut pas accéder à `/admin/save` avec les paramètres d'admin → 403
2. POST sur `/admin/save` sans token CSRF → 419
3. 6ème tentative de connexion depuis la même IP → 429
4. Changer son mot de passe invalide la session précédente (`session_version`)
5. Un `operateur` ne peut pas créer ou supprimer un utilisateur → 403 ou redirect

**Validation et uploads :**
6. Uploader un fichier HTML avec `Content-Type: image/jpeg` → rejeté "magic bytes invalides" (après A01)
7. Soumission d'un email SAV invalide (`"test@"`) → 400 (après A14)
8. SAV honeypot rempli → 400

**Logique métier centrale (nécessite MariaDB) :**
9. `upsert_admin` : créer un produit puis le modifier → tous les champs sont mis à jour
10. `upsert_operator` : vérifier que `client` et `emplacement` ne sont pas écrits pour un opérateur
11. Génération de numéros de série simultanée (2 threads, même préfixe) → pas de doublon
12. Workflow QC complet : scan → contrôle → OK → fin de fabrication → stock
13. Bundle : créer → expédier → supprimer bundle (admin) → produits restent en statut `Expedie`

**Mirror sync :**
14. Produit créé → `MirrorSyncService.run()` → présent dans `mirror_public_product_sheets`
15. Numéro dans `cms_public_hidden_serials` → absent du miroir après sync

**Export et performance :**
16. `export_rows_iter()` sur 2 000 produits → aucune erreur mémoire (après A02)
17. Rate limit API publique : 121ème requête dans la fenêtre → 429

**Traçabilité :**
18. Suppression d'un produit → présence du log `deleted` dans `logs_produits`
19. Réinitialisation du mot de passe d'un utilisateur → log `user_password_reset` (après A26)
20. Restauration d'un produit depuis la corbeille → `deleted_at` remis à NULL, log `restored`

---

## 10. FEUILLE DE ROUTE DE CORRECTION

### Phase 0 — Sécurisation immédiate *(avant toute extension du périmètre)*

| # | Travaux | Fichier(s) | Effort | Priorité |
|---|---------|-----------|--------|----------|
| 1 | Valider le MIME des uploads par magic bytes | `mirror_sync.py:_validate_public_asset_file` | M | **P0** |
| 2 | Limiter `export_rows()` — streaming par lots | `repositories/product.py` | S | **P0** |
| 3 | Activer `APSYS_SECURE_COOKIES=true` + HSTS en production | `.env` production | XS | **P0** |
| 4 | Supprimer `EXPOSE 8080` du Dockerfile | `Dockerfile` | XS | P1 |
| 5 | Documenter `--workers 1` obligatoire (rate limiter mémoire) | `README.md`, `docker-compose.yml` | XS | P1 |

---

### Phase 1 — Fiabilisation *(prochaine version)*

| # | Travaux | Fichier(s) | Effort | Priorité |
|---|---------|-----------|--------|----------|
| 1 | Implémenter sauvegarde automatique MariaDB | `docker-compose.yml` + script | M | P1 |
| 2 | Tests d'intégration MariaDB pour les upserts | `tests/` + CI (`testcontainers`) | L | P1 |
| 3 | Valider l'email SAV avec `email-validator` | `web/routes/sav.py:76` | XS | P1 |
| 4 | Ajouter `UniqueConstraint(product_id, field_id)` dans le modèle | `domain/models.py` | XS | P1 |
| 5 | Logger suppression et reset password utilisateur | `web/routes/users.py` | XS | P1 |
| 6 | Top 10 des tests prioritaires (sécurité, permissions) | `tests/` | M | P1 |

---

### Phase 2 — Correction d'architecture *(planifiée)*

| # | Travaux | Fichier(s) | Effort | Priorité |
|---|---------|-----------|--------|----------|
| 1 | Refactorer `MirrorSyncService` en 3 classes | `domain/mirror_sync.py` | L | P2 |
| 2 | Extraire `ProductSaveService` (déduplique admin + mobile) | `web/routes/admin.py`, `api/routes/product.py` | L | P2 |
| 3 | Écrire les révisions Alembic pour les 16 scripts SQL existants | `alembic/versions/` | L | P2 |
| 4 | Ajouter les index manquants (`emplacement`, `updated_by`) | Migration Alembic | XS | P2 |
| 5 | Dédupliquer `build_serial_url` | `mirror_sync.py`, `services.py` | XS | P2 |
| 6 | Fusionner `upsert_admin`/`upsert_operator` en méthode unique | `repositories/product.py` | S | P2 |
| 7 | Corriger le timing side-channel sur le login | `web/routes/auth.py` | S | P2 |
| 8 | Migrer `date_fab` vers `DATE NULL` | `domain/models.py` + Alembic | M | P2 |
| 9 | Épingler `mariadb:11.4.X` exactement | `docker-compose.yml` | XS | P2 |

---

### Phase 3 — Frontend et responsive *(amélioration)*

| # | Travaux | Fichier(s) | Effort |
|---|---------|-----------|--------|
| 1 | Auditer et supprimer `compatibility.css` si inutile | `static/css/legacy/` | S |
| 2 | Externaliser les styles inline (améliore CSP `'unsafe-inline'`) | Templates Jinja2 | L |
| 3 | Ajouter eslint sur les fichiers JS | Config CI | S |
| 4 | Versionnage des assets statiques (cache-busting) | `main.py`, templates | S |

---

### Phase 4 — Tests *(couverture complète)*

| # | Travaux | Fichier(s) | Effort |
|---|---------|-----------|--------|
| 1 | Top 20 des tests prioritaires complets | `tests/` | L |
| 2 | Tests de permissions et d'escalade de rôle | `tests/test_permissions.py` | M |
| 3 | Tests mirror sync (avec MariaDB testcontainer) | `tests/test_mirror_sync.py` | M |
| 4 | Tests workflow QC complet | `tests/test_quality_workflow.py` | M |

---

### Phase 5 — Performance et exploitation *(optimisation)*

| # | Travaux | Fichier(s) | Effort |
|---|---------|-----------|--------|
| 1 | Optimiser `quality_candidates` (filtre SQL au lieu de Python) | `repositories/product.py` | S |
| 2 | Rendre la fréquence de sync miroir configurable | `main.py`, `config.py` | S |
| 3 | Rotation des logs Docker + archivage long terme | `docker-compose.yml` | S |
| 4 | Évaluer Redis pour le rate limiting si passage multi-workers | `core/rate_limit.py` | L |

---

### Phase 6 — Personnalisation utilisateur et Directus *(évolution future)*

| # | Travaux | Fichier(s) | Effort |
|---|---------|-----------|--------|
| 1 | Créer table `user_preferences` (clé/valeur JSON par user) | Migration Alembic | S |
| 2 | Créer `UserPreferenceRepository` avec fallback sur valeur par défaut | `repositories/preferences.py` | S |
| 3 | Exposer `/api/preferences` (GET/POST, CSRF + auth) | `api/routes/preferences.py` | S |
| 4 | Injecter les préférences dans le contexte Jinja2 via `render()` | `core/templating.py` | S |
| 5 | Documenter l'isolation Directus — ne jamais connecter à la DB principale | `docs/DIRECTUS_CMS_DEPLOYMENT.md` | XS |

---

## ANNEXE — Glossaire des efforts

| Code | Durée estimée |
|------|---------------|
| XS | Moins d'1 heure |
| S | 1 à 4 heures |
| M | 0,5 à 2 jours |
| L | 2 à 5 jours |

---

*Rapport d'audit généré le 2026-06-26 — Application APSYS QR v2.4.0 — Aucun fichier applicatif modifié.*
