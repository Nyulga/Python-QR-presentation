# RAPPORT DE CHANTIER — Alembic source de vérité + durcissement prod

**Date :** 2026-06-28
**Branche :** `audit-lot5-refactor`
**Version :** 2.22.1 → **2.23.0**
**Périmètre :** base de données (schéma/migrations) + 2 correctifs sécurité P0
**Statut :** ✅ réalisé et validé end-to-end (non commité, non déployé)

---

## 1. Résumé exécutif

Avant ce chantier, le schéma de la base était produit par **quatre sources
concurrentes** :

1. `database/schema_mysql_v32.sql` monté en `docker-entrypoint-initdb.d` ;
2. `ensure_quality_control_schema()` (DDL idempotent au démarrage de l'app) ;
3. des `ALTER TABLE` manuels dans les scripts de déploiement NAS ;
4. Alembic — **présent mais jamais exécuté en production**.

Cause racine de l'inertie d'Alembic : il était déclaré en dépendance `dev`, donc
**absent de l'image Docker de production**. Conséquence concrète observée en
base : des **doublons mojibake** dans les données de seed (« Tête T4 » coexistant
avec « TÃªte T4 »), le fichier `.sql` ayant été chargé dans un charset différent
du DDL applicatif.

Le chantier fait d'**Alembic la source unique du schéma**, exécuté
automatiquement au démarrage du conteneur. Les trois autres sources sont
retirées ou rétrogradées. Profitant d'une base sans donnée à conserver
(déploiement de test), la bascule a été faite proprement et validée sur une
reconstruction complète.

---

## 2. Problèmes traités

| # | Problème | Gravité |
|---|----------|---------|
| 1 | Alembic absent de l'image de prod → migrations jamais appliquées | Élevée |
| 2 | 4 sources de schéma concurrentes → divergence et corruption de seed (mojibake) | Élevée |
| 3 | `ALTER` manuels dans le script de déploiement (fragile, non rejouable) | Moyenne |
| 4 | Défauts de config non sécurisés (`require_authentication=False`…) | **P0 sécurité** |
| 5 | Pas de modèle de config de production durcie | **P0 sécurité** |

---

## 3. Modifications réalisées

### 3.1 Base de données — Alembic source unique

| Fichier | Changement |
|---|---|
| `pyproject.toml` | `alembic` déplacé de `[dev]` vers les dépendances **runtime** (présent dans l'image) |
| `docker-entrypoint.sh` *(nouveau)* | Exécute `alembic upgrade head` puis `exec` du serveur |
| `Dockerfile` | Copie `alembic/`, `alembic.ini`, `docker-entrypoint.sh` ; `ENTRYPOINT` sur l'étage **intranet uniquement** (le public lit la base miroir) |
| `docker-compose.yml` | **Retrait** du mount `schema_mysql_v32.sql` (`docker-entrypoint-initdb.d`) |
| `alembic/versions/0007_seed_reference_data.py` *(nouveau)* | Migration de seed (familles + sous-ensembles + rattachement) en **UTF-8 garanti**, idempotente (`INSERT IGNORE`) |
| `app/core/database.py` | `ensure_quality_control_schema()` rétrogradé en **filet idempotent subordonné** à Alembic (docstring de dépréciation ; ne porte plus d'évolution de schéma) |
| `deploy-v2.22.1-nas.sh` *(gitignored)* | Suppression de l'étape `[3d]` (ALTER `category_id` manuel) ; le tar inclut `alembic.ini` + `docker-entrypoint.sh` ; en-tête/footer mis à jour |
| `docs/DEPLOY_MIGRATIONS.md` | Réécriture du flux : migrations auto via entrypoint (remplace l'ancienne règle « jamais d'auto-run »), table des révisions 0001→0007 |

### 3.2 Sécurité — 2 P0

| Fichier | Changement |
|---|---|
| `app/core/config.py` | Défauts **fermés par défaut** : `require_authentication=True`, `public_qr_enabled=False`, `public_sav_enabled=False`. Si le `.env` omet ces variables, l'app reste verrouillée (plus de fuite serial/produit/statut anonyme) |
| `.env.production` *(nouveau, gitignored)* | Modèle de config prod durcie : `APSYS_ENV=production`, `SECURE_COOKIES=true`, `ENABLE_HSTS=true`, clé secrète forte générée, réseau borné au LAN du NAS, surfaces publiques fermées, mots de passe DB en `CHANGE-ME` |

### 3.3 Versioning

`pyproject.toml`, `app/__init__.py`, `CHANGELOG.md` → **2.23.0**.

---

## 4. Validation (preuves)

Reconstruction clean-slate locale : `docker compose down -v` + `up -d --build`.

| Contrôle | Résultat |
|---|---|
| Entrypoint au boot | ✅ `alembic upgrade head` exécute la chaîne **0001 → 0007** puis lance uvicorn |
| Santé applicative | ✅ `/health` = 200 `{"status":"ok","database":"ok"}` |
| Page réelle | ✅ `/` = HTTP 200, page « Connexion » rendue |
| Version Alembic en base | ✅ `alembic_version = 0007_seed_reference_data` |
| Tables CMS mortes | ✅ **absentes** (révision 0005 les supprime ; le boot DDL ne le faisait jamais) |
| Seeds | ✅ **8 / 8 distincts**, UTF-8 correct — plus aucun doublon mojibake |
| Colonnes critiques (`Serial_Number`, `product_custom_fields`, `controles_qualite`, `quality_control_rules`) | ✅ identiques au schéma attendu, **dont `category_id`** (ex-ALTER manuel) |
| Lint | ✅ `ruff check` — All checks passed |
| Conteneurs | ✅ `apsys-qr-app`, `apsys-qr-db`, `apsys-qr-backup` *healthy* |

---

## 5. Points d'attention avant commit / déploiement

1. **`docker-entrypoint.sh` est gitignored** alors qu'il est **requis dans
   l'image** (référencé par le Dockerfile). À désignorer avant tout commit,
   sinon l'image ne se construira pas après un clone propre.
2. **`deploy-v2.22.1-nas.sh` et `.env.production` gitignored** : modifs présentes
   sur disque uniquement (comportement attendu pour `.env.production` ; à
   décider pour le script de déploiement).
3. **Adoption sur une base existante déjà peuplée** (hors table rase) :
   exécuter une fois `alembic stamp head` avant le premier boot avec entrypoint,
   pour éviter de rejouer des révisions déjà reflétées. (Sans objet ici : base
   vierge.)
4. **Non commité, non déployé sur le NAS.**

---

## 6. Backlog prod restant (hors périmètre de ce chantier)

- Tests d'intégration MariaDB en CI (`testcontainers` déjà présent dans `[dev]`) —
  13 tests d'intégration ne s'exécutent pas sans base.
- Test fragile `test_full_sheet_renders_pdf` (assert sur le contenu non
  décompressé du PDF) à réparer.
- Retrait définitif de `ensure_quality_control_schema()` une fois Alembic
  éprouvé en production.
- Backup automatique déjà en place (service `apsys-backup`) — à reconfirmer
  après mise en prod réelle.

---

*Rapport généré le 2026-06-28 — chantier « Alembic source de vérité » v2.23.0.*
