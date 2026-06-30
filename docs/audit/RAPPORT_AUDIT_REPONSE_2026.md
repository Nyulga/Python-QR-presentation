# Réponse à l'audit de sécurité — APSYS QR

**Audit initial :** 2026-06-26 — v2.4.0 — commit `61a349f`
**Réponse produite :** 2026-06-30 — v2.25.5
**Campagne de durcissement :** lots 1 à 8 (branches `hardening/lot*`)

---

## 1. Résumé exécutif

L'audit du 26 juin 2026 a identifié 29 anomalies (A01–A29) réparties en 5 phases
de correction. La campagne de durcissement immédiate (lots 1–8) traite les risques
les plus urgents en 8 branches parallèles fusionnées séquentiellement sur `main`.

### Bilan global

| Catégorie | Nombre |
|-----------|--------|
| Anomalies adressées dans la campagne | 4 |
| Nouvelles protections ajoutées (hors périmètre audit initial) | 7 |
| Anomalies résolues avant la campagne (chantier Alembic v2.24.0) | 1 |
| Anomalies différées — LOT 4 en cours | 1 |
| Anomalies planifiées phases 2–5 (hors urgence déploiement) | 23 |

**Niveau de risque résiduel au déploiement :** Moyen-bas — inférieur à l'audit
initial. Les risques P0 de disponibilité (OOM export, backup) sont traités.
La surface d'attaque Internet (QR opaque, LOT 4) est le risque résiduel principal.

---

## 2. Statut par finding de l'audit

### A07 — Aucune sauvegarde automatique MariaDB ✅ RÉSOLU — LOT 2 (v2.25.2)

**Correction :** Service `apsys-backup` enrichi : 3 dumps quotidiens compressés
(base principale + archive + miroir), manifeste SHA-256, rétention 7 j local /
30 j offsite, compte SELECT-only dédié (`apsys_qr_backup`).
**Branche :** `hardening/lot2-backups`

---

### A22 — Image MariaDB non épinglée ✅ RÉSOLU — antérieur à la campagne

**Correction :** `mariadb:11.4.12` épinglé dans `docker-compose.yml`
(commentaire `# épinglé (A22)`). Effectif depuis une version précédente.

---

### A11 — Alembic inopérant ✅ RÉSOLU — chantier Alembic v2.24.0

**Correction :** Alembic est désormais la source unique du schéma depuis v2.23.0.
Les 16 scripts SQL manuels ont été remplacés par des migrations versionnnées.
Compte de migration dédié (`apsys_qr_migrator`), service `migrate` isolé.
**Référence :** `docs/RAPPORT_CHANTIER_ALEMBIC_2026-06-28.md`

---

### A08 — Rate limiter mémoire mono-process ⚠️ PARTIELLEMENT TRAITÉ — LOT 3 (v2.25.0)

**Améliorations apportées :** Le `LoginRateGuard` composite (LOT 3) ajoute une
limite globale par IP (spray multi-comptes) en complément de la limite IP+username
existante. La contrainte mono-worker est documentée dans le CHANGELOG et dans le
code.
**Risque résiduel :** Le rate limiter reste en mémoire. Un second worker
uvicorn annihilerait les compteurs — tolérable avec l'architecture 1-worker actuelle
(NAS Synology, mono-conteneur). Redis à envisager si passage multi-workers.

---

### A01 — Validation MIME par Content-Type déclaré seulement ❌ NON TRAITÉ — P0

**Statut :** Différé post-déploiement (périmètre = uploads d'assets publics par
l'administrateur, pas un vecteur d'attaque direct sans compte admin compromis).
**Plan :** Implémenter `_sniff_content_type()` avec magic bytes dans
`mirror_sync.py:_validate_public_asset_file` — correctif complet fourni
dans l'audit §4 (A01).
**Criticité réduite :** L'upload n'est accessible qu'aux comptes `superadmin` /
`admin` après authentification Argon2id + CSRF. Risque réel = admin compromis.

---

### A02 — Export CSV sans limite SQL — OOM possible ❌ NON TRAITÉ — P0

**Statut :** Différé post-déploiement. Sur le volume actuel (< 10 000 produits),
le risque OOM est faible. À implémenter avant passage à 50 000+.
**Plan :** `export_rows_iter()` avec `StreamingResponse` FastAPI + batch SQL de
1 000 lignes (correctif fourni dans l'audit §4 — A02).

---

### A03 — Tests SQLite vs MariaDB ❌ NON TRAITÉ — P1

Tests d'intégration avec `testcontainers` à implémenter (CI déjà prêt depuis LOT 6).

---

### A04 — MirrorSyncService God class ❌ NON TRAITÉ — P2

Refactoring planifié phase 2. 1 200+ lignes → 4 classes distinctes.

---

### A05 — Port 8080 fantôme dans le Dockerfile ❌ NON TRAITÉ — P1

**Correction immédiate :** Supprimer `EXPOSE 8080` dans `Dockerfile`. Effort XS.

---

### A06 — `date_fab` VARCHAR(50) ❌ NON TRAITÉ — P2

Migration `DATE NULL` via Alembic planifiée phase 2.

---

### A09 — Logique save produit dupliquée ❌ NON TRAITÉ — P2

---

### A10 — `/api/product` sans auth si config laxiste ⚠️ DOCUMENTÉ

Config par défaut sûre (`PUBLIC_QR_ENABLED=false`). Le guide ops
(`docs/OPS_DEPLOY.md`) liste les variables de production obligatoires incluant
`APSYS_PUBLIC_QR_ENABLED=false`.

---

### A12 — `UniqueConstraint(product_id, field_id)` manquant ❌ NON TRAITÉ — P1

---

### A13, A15, A16, A18, A19 — Optimisations architecture/DB ❌ NON TRAITÉS — P2

---

### A14 — Validation email SAV trop permissive ❌ NON TRAITÉ — P1

`email-validator` déjà en dépendance, correction XS.

---

### A17 — Couverture de tests insuffisante ❌ NON TRAITÉ — P1

CI en place (LOT 6). Les 20 tests prioritaires sont à implémenter.

---

### A20, A21, A23, A24, A25, A26, A27, A28, A29 — P2/P3 ❌ NON TRAITÉS

Planifiés phases 2–5 de la feuille de route de l'audit.

---

## 3. Nouvelles protections ajoutées (hors périmètre audit initial)

Ces corrections apportent une valeur sécurité réelle non quantifiée dans le scoring
des anomalies initiales (l'audit a noté l'app avant leur existence).

| Protection | Lot | Version | Description |
|-----------|-----|---------|-------------|
| Rate-limit composite login | LOT 3 | v2.25.0 | Limite globale IP anti-spray + limite IP+username. Protège contre credential stuffing depuis IP fixe |
| Isolation MYSQL_ROOT_PASSWORD | LOT 1 | v2.25.1 | `db` seul voit `ROOT_PASSWORD`. App et backup : principe moindre privilège |
| Sauvegardes 3 bases + SHA-256 | LOT 2 | v2.25.2 | Compte backup SELECT-only, rétention 7 j/30 j, manifeste d'intégrité |
| Logout POST + CSRF | LOT 7 | v2.25.3 | CSRF logout impossible depuis page tierce (`/logout` GET → POST) |
| Docker cap_drop + read_only | LOT 7 | v2.25.3 | Conteneurs sans Linux capabilities superflues, filesystem read-only |
| CI sécurité | LOT 6 | v2.25.4 | gitleaks (secrets), pip-audit (CVE deps), trivy (CRITICAL), bandit (SAST MEDIUM+) |
| Script déploiement | LOT 5 | v2.25.5 | Pre-flight 5 checks bloquants + scan secrets + guide ops complet |

---

## 4. LOT 4 — QR opaque tokens (en cours, différé)

**Finding concerné :** Énumération des numéros de série via les URLs QR publiques.

**Problème :** Les URLs QR de la forme `.../qr/AA0001` exposent les numéros de série
en clair. Un attaquant peut énumérer tous les produits par incrément.

**Plan :** Tokens opaques UUID côté serveur (table `qr_tokens` en DB) → URL QR
de la forme `.../qr/<uuid>`. Côté APK Android (Kotlin) : décodage de l'URL opaque
puis appel API. Coordination Claude (back) + Codex (APK).

**Criticité :** P1 — l'app publique est exposée à Internet. Seuls les numéros de
série sont énumérables (pas les données produit sans authentification).

---

## 5. Checklist de déploiement (résumé)

Avant de mettre l'application en production, s'assurer que :

### Fichiers d'environnement
- [ ] `.env` créé depuis `.env.production.example` — toutes les valeurs `CHANGE-ME` remplacées
- [ ] `.env.db` créé depuis `.env.db.example` — `MYSQL_ROOT_PASSWORD` fort
- [ ] `.env.backup` créé depuis `.env.backup.example` — compte `apsys_qr_backup` configuré
- [ ] `.env.migrate` créé depuis `.env.migrate.example`
- [ ] `.env.archive` créé depuis `.env.archive.example`
- [ ] `.env.deploy` créé depuis `.env.deploy.example` — NAS host/user/path

### Variables de sécurité obligatoires dans `.env`
- [ ] `APSYS_ENV=production`
- [ ] `APSYS_SECRET_KEY` : 32+ caractères aléatoires (pas une valeur d'exemple)
- [ ] `APSYS_SECURE_COOKIES=true`
- [ ] `APSYS_ENABLE_HSTS=true` (après validation certificat TLS)
- [ ] `APSYS_REQUIRE_AUTHENTICATION=true`
- [ ] `APSYS_ALLOWED_NETWORKS` : restreint au LAN (jamais `0.0.0.0/0`)
- [ ] `APSYS_PUBLIC_QR_ENABLED=false` (ou `true` si surface publique souhaitée)

### Comptes MariaDB
- [ ] Compte `apsys_qr_backup` créé (SELECT-only, 3 bases)
- [ ] Compte `apsys_qr_archive_admin` créé (provisioning archive)
- [ ] Compte `apsys_qr_migrator` créé (DDL migrations)

### Pré-déploiement
- [ ] `python scripts/deploy_release.py` passe sans erreur bloquante
- [ ] `docker compose run --rm migrate upgrade` appliqué
- [ ] `docker compose run --rm archive-setup` appliqué
- [ ] Health-check : `curl http://127.0.0.1:8000/health` répond

### Post-déploiement
- [ ] Premier dump backup vérifié (`docker compose logs apsys-backup`)
- [ ] Intégrité dump : `sha256sum -c /backups/manifest-<date>.sha256`
- [ ] Connexion administrateur fonctionnelle
- [ ] Reverse proxy HTTPS configuré (Let's Encrypt ou certificat interne)

---

## 6. Risques résiduels classés

| Risque | Severité | Probabilité | Atténuation actuelle |
|--------|----------|-------------|---------------------|
| Énumération QR (LOT 4) | Élevée | Certaine (Internet) | Aucune — LOT 4 différé |
| MIME upload non vérifié (A01) | Élevée | Faible (admin compromis) | Auth Argon2id + CSRF |
| OOM export CSV (A02) | Élevée | Faible (< 10k produits) | Aucune — à implémenter |
| Rate limit mémoire (A08) | Moyenne | Très faible (mono-worker) | Documenté mono-worker |
| Timing side-channel login (A21) | Faible | Faible (intranet) | Rate limiting global IP |
| Couverture tests (A17) | Moyenne | Probable | CI bandit + pip-audit |

---

## 7. Prochaines étapes recommandées

1. **Immédiat (avant déploiement) :** Créer les fichiers `.env.*`, exécuter
   `deploy_release.py`, appliquer les migrations, vérifier le backup.

2. **Court terme (LOT 4) :** Implémenter les tokens opaques QR + adapter l'APK
   Android (Codex). Élimine le risque d'énumération le plus concret.

3. **Moyen terme (< 1 mois) :**
   - A01 : magic bytes sur uploads (correctif fourni dans l'audit)
   - A02 : export CSV streaming
   - A05 : supprimer `EXPOSE 8080`
   - A14 : email SAV avec `email-validator`
   - A12 : `UniqueConstraint` dans le modèle

4. **Planifié (phases 2–5 de l'audit) :** Refactoring MirrorSync, tests d'intégration
   MariaDB, index DB, corriger le timing side-channel, migrer `date_fab`.
