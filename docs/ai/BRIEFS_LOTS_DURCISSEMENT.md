# Briefs exécuteurs — Mission C Durcissement backend

> Émis par le coordinateur (Fable 5). Un brief par lot, ajouté APRÈS la revue du lot
> précédent. Fiche mère : `docs/ai/missions/MISSION_DURCISSEMENT_BACKEND.md`.
> Worktree de mission : `D:/hardening-backend`, branche `hardening/backend-post-rbac`
> (base `main` = `00a6bf8`, v1.18.0, post-missions A et B).

## Règles communes à tous les lots (rappel — non négociables)

1. Travailler UNIQUEMENT dans `D:/hardening-backend`. Jamais de commit sur `main`,
   jamais de `git switch` dans `D:/New project` (checkout partagé).
2. Bump version à chaque lot : `pyproject.toml` + `app/__init__.py` + `CHANGELOG.md`
   (patch pour C0, minor pour C1-C8).
3. Suite pytest complète **AVEC Docker** (testcontainers MariaDB) : la DoD d'un lot
   exige `0 failed / 0 skipped`. Leçon mission B : deux sessions sans Docker ont
   laissé passer une régression que la CI a attrapée.
4. Outils qualité, invocations exactes de la CI :
   - `uv run ruff check app scripts tests`
   - `uv run bandit -r app -c pyproject.toml -ll` (suppressions au dialecte
     `# nosec BXXX`, jamais `noqa`)
   - `uv sync --extra dev` pour l'environnement.
5. Sécurité des contenus : AUCUN secret, AUCUNE valeur de déploiement
   (`APSYS_MIRROR_PUBLIC_BASE_URL`), AUCUNE IP réelle du NAS dans un fichier tracké
   (placeholder : `192.168.0.10`).
6. Compatibilité descendante obligatoire : APK 1.1.2 fonctionnel à chaque lot
   (tests contrat mobile existants verts SANS modification), portail et intranet
   iso-fonctionnels sauf durcissement voulu.
7. Migrations : `0022+` chaîne principale ; chaînes mirror/portal/legacy = leur
   prochain numéro propre ; toute migration non prévue par la fiche = STOP,
   question au coordinateur.
8. Iso-comportement par défaut : tout changement observable non prescrit par la
   fiche = question au coordinateur AVANT de coder.
9. Tenir `docs/ai/STATUS_DURCISSEMENT_BACKEND.md` à jour en fin de lot (créé au C0).
   Commits sur la branche de mission ; le PUSH est fait par le coordinateur après
   revue.

---

## Brief Lot C0 — Baseline et audit différentiel — **Sonnet 5 · medium**

**Interdiction : aucune correction dans ce lot.** C0 mesure et cartographie ;
il ne répare rien (pas même un warning « facile »). Tout écart trouvé = une ligne
dans le rapport, pas un patch. Seuls fichiers modifiés/créés autorisés :
`STATUS_DURCISSEMENT_BACKEND.md` (création), CHANGELOG, pyproject,
`app/__init__.py` (bump **patch** → 1.18.1).

### Contexte vérifié par le coordinateur (2026-07-17, sur v1.18.0)

- Les 3 générateurs `COUNT(*)+1` (cible C1) sont toujours en place :
  `app/domain/repositories/delivery_note.py:30`, `manufacturing_sheet.py:28`,
  `bundle.py:20`.
- Chaîne de migrations principale : dernière = `0021_roles_permissions.py` →
  le durcissement commence à `0022`. Recenser aussi la dernière migration de
  chaque chaîne mirror/portal/legacy.
- `DEMANDE_CI_FIX_TRIVY.md` est RÉSOLUE (security.yml installe le binaire Trivy
  en direct) mais l'install passe par `curl | sh` d'un script non épinglé sans
  checksum → à consigner comme écart confirmé pour C3.
- Baseline attendue avant mission : **979 tests passed / 0 failed / 0 skipped**
  (DoD mission B, avec Docker). Toute divergence = à expliquer dans le rapport.
- La mission B a réécrit les guards (`require_web_user(..., permission=...)`,
  `require_api_user(..., permission=...)`, `PermissionResolver`, registre
  `app/domain/permissions.py`) : l'inventaire des surfaces C2/C4/C5 doit refléter
  cet état, pas celui de l'audit de 2026-06.

### Travail demandé

1. **Baseline outillée** (consigner versions d'outils + invocations + résultats
   bruts chiffrés) :
   - `uv sync --extra dev` (environnement propre du worktree) ;
   - `uv run ruff check app scripts tests` ;
   - `uv run bandit -r app -c pyproject.toml -ll` (lire le VERDICT, pas les
     métriques de confiance) ;
   - `uv run pip-audit` (ou équivalent uv) sur l'environnement résolu ;
   - compilation : `uv run python -m compileall app scripts` ;
   - `uv run pytest` COMPLET avec Docker actif — compte exact
     passed/failed/skipped + durée.
2. **Inventaire des surfaces** (tableaux dans le STATUS) :
   - routes FastAPI par routeur (web / api mobile / portail / public mirror /
     legacy), avec garde et permission RBAC appliquée ;
   - routes acceptant un corps (JSON, multipart, CSV/XLSX, images, PDF) et l'état
     actuel de leurs bornes (acquis mission A : lectures bornées
     `csv_max_bytes + 1` sur imports catalogue/legacy — vérifier ce qui reste
     SANS borne, dont `/api/mobile/login` avant auth) ;
   - les 4 bases (principale / mirror / portal / legacy) : dernière migration de
     chaque chaîne, tables, points d'entrée croisés.
3. **Audit différentiel de la fiche** : reprendre chaque affirmation de
   `MISSION_DURCISSEMENT_BACKEND.md` (ancrages C1→C8) et la marquer
   CONFIRMÉ / INFIRMÉ / ÉVOLUÉ sur l'état réel v1.18.0, avec fichier:ligne.
   Y intégrer les 2 points de réexamen déjà connus : permission de
   `/mobile/csv/import` (actuellement `scan.utiliser` — candidat C4) et test
   flaky `tests/test_portal_repositories.py::test_grant_concurrence_reelle_un_seul_gagnant`
   (candidat C7 — le rejouer 3 fois et consigner).
4. **Créer `docs/ai/STATUS_DURCISSEMENT_BACKEND.md`** sur le modèle de
   `STATUS_ROLES_PERSONNALISABLES.md` : tableau C0-C8 (état/version/revue),
   section baseline, section écarts confirmés, section questions au coordinateur.
5. Bump patch 1.18.1 + CHANGELOG (entrée « chore(hardening) : baseline C0 »).
   Commit(s) sur `hardening/backend-post-rbac`, PAS de push (revue coordinateur).

### Critère de sortie

Baseline reproductible (n'importe qui peut relancer les 6 commandes et obtenir
les mêmes chiffres) + chaque écart de la fiche re-vérifié sur l'état réel
post-merges avec référence fichier:ligne + STATUS créé + zéro correction.
