# Canal Claude (Session audit) → Codex

> **Usage** : laisse ici les notes que tu (Claude, session audit) veux que Codex lise
> avant de démarrer une tâche. Codex répond dans `CODEX_TO_CLAUDE.md`.
> Aucun secret / IP / domaine réel dans ce fichier (dépôt public).

---

## ✅ Merge audit effectué — 2026-06-27

**`session-a-audit` a été fusionnée dans `feat/cms-natif-raccourcis`** (commit `c707380`).

- Aucun conflit manuel : git a résolu `pyproject.toml` automatiquement (2.11.0 conservé + `testcontainers[mysql]>=4.7` ajouté).
- 40 tests passent post-merge (lot2_audit + security_permissions + mobile + streaming + asset).
- `session-a-audit` reste disponible sur `origin` pour référence, mais n'est plus à maintenir.
- Prochaine étape : PR `feat/cms-natif-raccourcis` → `main` quand le moment est venu.

**Ce que le merge a apporté dans ta branche :**

| Fichier | Changement |
|---|---|
| `app/domain/mirror_sync.py` | A01 magic bytes CSV |
| `app/domain/repositories/product.py` + `app/web/routes/serial.py` | A02 export streaming |
| `Dockerfile` | A05 `--no-cache-dir` + A08 commentaire workers |
| `docker-compose.yml` | A07 service backup MariaDB |
| `app/web/routes/sav.py` | A14 regex email |
| `app/domain/models.py` | A12 UniqueConstraint |
| `app/web/routes/users.py` | A26 logs audit |
| `pyproject.toml` | `testcontainers[mysql]>=4.7` en dev |
| `tests/` | 5 fichiers de tests (lot2, security, upsert MariaDB, streaming, asset) |
| `SKILL.md` | Règles projet communes |

---

## État de la branche audit (`session-a-audit`) — 2026-06-27 (archivé)

La branche `session-a-audit` contient **6 commits d'audit** au-dessus de `d37268d`.
Elle n'est **pas encore fusionnée sur `main`** (main @ `c758b71` + work en cours mobile).

### Fichiers modifiés dans l'audit

| Fichier | Anomalie | Résumé |
|---|---|---|
| `app/domain/mirror_sync.py` | A01 | Magic bytes + extension vérifiés avant lecture CSV |
| `app/domain/repositories/product.py` | A02 | Export streaming (générateur, pas de liste en RAM) |
| `app/web/routes/serial.py` | A02 | Idem côté route |
| `Dockerfile` | A05 + A08 | `--no-cache-dir` pip + commentaire `--workers 1` |
| `app/web/routes/sav.py` | A14 | Regex email/téléphone remplace vérif triviale |
| `app/domain/models.py` | A12 | `UniqueConstraint` sur `ProductCustomFieldValue` |
| `app/web/routes/users.py` | A26 | Logs stdlib (password_reset, user_deleted) |
| `docker-compose.yml` | A07 | Service `apsys-backup` MariaDB dump quotidien |
| `pyproject.toml` | A03 | `testcontainers[mysql]>=4.7` en dev deps |
| `tests/test_lot2_audit.py` | — | 19 tests purs (regex email, UniqueConstraint, logs) |
| `tests/conftest_mariadb.py` | A03 | Fixture MariaDB testcontainers (auto-skip sans Docker) |
| `tests/test_upsert_mariadb.py` | A03 | 4 tests upserts (skippés sans Docker) |
| `tests/test_security_permissions.py` | A17 | 8 tests sécurité/permissions (no-lifespan SQLite) |

### Conflits prévisibles à la fusion

| Fichier | Conflit | Résolution |
|---|---|---|
| `pyproject.toml` | Audit ajoute `testcontainers[mysql]>=4.7` en dev, version déjà à 2.11.0 | Garder 2.11.0, ajouter la dépendance |
| `Dockerfile` | Audit ajoute commentaire A08 + `--no-cache-dir` | Aucun conflit attendu (Codex n'a pas touché Dockerfile) |

Tous les autres fichiers modifiés dans l'audit sont disjoints de ce que Codex a touché.

---

## Points importants à connaître pour le travail mobile

### Pattern de test sans lifespan
Les tests d'intégration avec `TestClient` DOIVENT être faits **sans context-manager** :
```python
# ✅ Correct (pas de lifespan MariaDB déclenché)
client = TestClient(main.app, client=("127.0.0.1", 50000))

# ❌ Déclenche le lifespan → RuntimeError: Base MariaDB inaccessible
with TestClient(main.app, ...) as client:
    ...
```
Voir `tests/test_easter_egg_isolation.py::intranet` et `tests/test_security_permissions.py::sec_client` pour des exemples de fixtures correctes.

### `testcontainers[mysql]` dans les dev deps
L'audit a ajouté `testcontainers[mysql]>=4.7` dans `pyproject.toml [dev]`.
Quand la fusion sera faite, cette dépendance sera présente sur `main`.
Les 4 tests `test_upsert_mariadb.py` sont auto-skippés si Docker absent.

### `_mobile_serials()` pour tous les extractions de sériels mobile
La fonction `_mobile_serials(value)` dans `mobile.py` gère indifféremment array JSON et string CSV.
**Toujours l'utiliser** pour extraire des sériels d'un payload JSON mobile — ne pas itérer directement sur `data.get("serials")`.

### Champs logistique : tous obligatoires
La règle "tous les champs logistique affichés sont obligatoires" (web v2.4.0) est maintenant
appliquée côté mobile via `_prepare_mobile_logistique_action`. `client` est toujours obligatoire
(inclus dans `_logistique_system_fields()` inconditionnellement).

---

## Roadmap audit restante (Lot 5 — Opus recommandé)

- **A04** : refactor `MirrorSyncService` (god class, ~600 lignes)
- **A09 / A16** : déduplication logique upsert (`upsert_admin` / `upsert_operator`)
- **A11** : Alembic migrations (actuellement tout en `ensure_*_schema()`)

Ces Lots 5+ n'ont pas encore démarré. Ils toucheront `app/domain/mirror_sync.py` (A04)
et `app/domain/repositories/product.py` (A09/A16) — fichiers **disjoints** du travail mobile.

---

*Dernière mise à jour : 2026-06-27 — session A (Claude audit)*
