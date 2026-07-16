# STATUS — Mission Import/Export produits (feat/import-export-produits)

> Tenu à jour par **chaque session** (coordinateur et exécuteurs) à la fin de son
> intervention. Fiche mission : `MISSION_IMPORT_EXPORT_PRODUITS_WEB.md` ·
> briefs : `BRIEFS_LOTS_IMPORT_EXPORT.md`.

## Règles de la mission (rappel exécuteurs)

1. Lire `SKILL.md` racine + la fiche mission + le brief de son lot AVANT de coder.
2. **Un seul exécuteur à la fois** sur ce worktree — vérifier ici que le lot précédent
   est marqué « revu coordinateur » avant de commencer.
3. Commits sur `feat/import-export-produits` uniquement (jamais `main`),
   messages en français, format `feat|fix|chore(scope): description — vX.Y.Z`.
4. Bump **minor** + CHANGELOG à chaque lot fonctionnel livré (base 1.6.3).
5. `ruff check` propre + suite pytest verte avant de marquer le lot livré.
6. Mettre à jour le tableau ci-dessous + la section « Journal » en fin de lot.

## Avancement

| Lot | Contenu | Modèle | Statut | Version | Revue coordinateur |
|---|---|---|---|---|---|
| 0 | Setup worktree + fiches | Fable 5 (coordinateur) | ✅ livré 2026-07-16 | — (docs only) | — |
| 1 | Retrait bouton « Export complet » (D1) | Haiku 4.5 | ✅ livré 2026-07-16 | 1.6.4 | ✅ 2026-07-16 |
| 2 | Historique générations séries (D2) | Sonnet 5 | ⬜ à faire | | ⬜ |
| 3 | Export XLS + impression vue filtrée (D3) | Opus 4.8 | ⬜ à faire | | ⬜ |
| 4 | Import Excel/réf/fusion/colonnes + verrou superadmin (D4+D5) | Opus 4.8 | ⬜ à faire | | ⬜ |
| 5 | Tests + finitions + doc déploiement | Sonnet 5 | ⬜ à faire | | ⬜ |

## Journal

- **2026-07-16 — Revue Lot 1 (coordinateur, Fable 5)** : ✅ APPROUVÉ avec 1 correctif.
  Diff conforme (2 ancres `/serials/export` retirées de `generate.html` seul ;
  `manage.html`, `/serials/export-last` et la route intacts). Oubli corrigé par le
  coordinateur : `app/__init__.py` resté à 1.6.3 → 1.6.4 (c'est LA version affichée
  UI/API/journal des bugs — rappel exécuteurs : le bump = pyproject **+ __init__.py**
  + CHANGELOG). Vérifié : parse Jinja du template, `tests/test_serials_generate_route.py`
  4 passed (env uv + testcontainers opérationnel dans le worktree). Feu vert Lot 2.

- **2026-07-16 — Lot 1 (Haiku 4.5)** : suppression des 2 ancres `/serials/export` de
  `app/templates/serial/generate.html`. Zéro back. Commit `cf162c5` v1.6.4.
  Vérif : manage.html exporte toujours (lignes 19, 23), route inchangée.
  Prêt pour revue coordinateur.

- **2026-07-16 — Lot 0 (coordinateur, Fable 5)** : worktree `D:/feat-import-export`
  créé depuis `origin/main` @ `7cf500b` (v1.6.3). Fiche mission v3 (D5 ajouté,
  décisions Q1-Q6 actées par le PO), briefs des lots 1-5, et fiche de la mission
  suivante `MISSION_ROLES_PERSONNALISABLES.md` committées. État de l'existant
  re-vérifié contre `origin/main` : périmètre intact malgré le merge du portail
  client (PR #41/#42/#43).
