# Évaluation Mission V3 — par l'exécuteur de la vague 2 (SKILL §4 / §4.1)

> Rédigé par l'instance qui vient de livrer la **vague 2** (PRs #21/#23/#24/#26/#27,
> soit 50/54 des `commit()` routes web migrés vers `app/application/`). Mon avis
> s'appuie sur ce que J'AI RÉELLEMENT RENCONTRÉ en faisant le même pattern 5 fois.
> À verser au Lot 0 de V3.

## Évaluation SKILL §4

```
Modèle ou agent utilisé (vague 2)     : Claude Opus 4.8 (claude-opus-4-8)
Version réellement connue             : connue
Niveau d'effort estimé pour V3        : moyen d'ensemble ; ÉLEVÉ sur Lot 3 (API mobile) et Lot 6 (domaine)
Compréhension du projet               : ~90 % (je viens de refactorer ces routes ; l'API mobile un cran moins)
Confiance — lots mécaniques (2/4/5)   : ~90 % (pattern déjà posé et prouvé 5×)
Confiance — Lot 3 (API mobile)        : ~65 % (sémantique batch/partiel/HTTP-200-erreur réellement subtile)
Capacités pertinentes                 : fortes (refactor transactionnel iso-fonctionnel Python/FastAPI)
```

## Risques principaux (vécus, pas théoriques)

1. **Lot 3 = LE risque.** Confirmé par la fiche : HTTP 200 avec erreur dans le payload
   (`/mobile/ship`, bundle), batch à succès partiel qui committe le partiel, rollbacks
   conditionnels dans `mobile/logistique.py`. Ici, un `with transaction(db):` global
   CHANGERAIT la sémantique (tout ou rien au lieu de partiel). → **caractériser d'abord
   par un test** (état après un batch mi-succès), puis reproduire transaction-par-élément
   si c'est le comportement actuel. Opus + réflexion étendue justifiés.

2. **Cycle d'import `application → présentation` (piège que j'ai heurté 2×).**
   `_selected_category` est partagé par `web/routes/{admin,quality}.py` ET
   `api/routes/{product,quality}.py` (+ une copie dans `mobile_payloads.py`). Si un cas
   d'usage `app/application/` l'importe depuis `app/web/routes/category_selection.py`,
   Python déclenche `app/web/routes/__init__` → import des routes → retour circulaire →
   crash. **Solution éprouvée (déjà faite en M4 pour `attach_reference_labels`)** :
   relocaliser `_selected_category` dans `app/application/catalogue/` et laisser
   `category_selection.py` le **ré-exporter** (`# noqa: F401`) → zéro fichier appelant
   cassé. À faire AVANT les Lots 3 et 5. Idem pour tout helper de domaine encore logé
   sous `app/web/routes/`.

3. **`main` bouge vite → collisions version/CHANGELOG systématiques.** Pendant la vague 2,
   `main` a sauté 2.62.x → **2.64.1** (features Règles QC + Fiche Client mergées en
   parallèle). J'ai re-mergé + rebumpé à CHAQUE PR. → petites PR par lot (comme prévu §8),
   discipline de re-merge, et NE PAS s'étonner du conflit CHANGELOG (toujours résoluble :
   empiler mon entrée au-dessus, renuméroter au-dessus de la version de `main`).

4. **Faux positifs de compteur.** Certaines routes committent DÉJÀ proprement :
   - `web/routes/serial.py::serials_action` utilise le CM `transaction(db)` (pas de
     `.commit(` littéral) → déjà conforme, le laisser tel quel ;
   - plusieurs `commit()` ne persistent qu'un **log d'audit d'export** (étiquettes bundle,
     exports série) → extraire juste `log + commit` dans un mini cas d'usage `tracer_*`,
     le rendu du fichier reste en présentation.
   La sentinelle (Lot 1) doit compter les `.commit(`/`.rollback(` **littéraux** ; les
   `with transaction(db):` n'en contiennent pas dans le fichier route, donc n'apparaissent
   pas — cohérent avec l'allowlist qui « ne peut que décroître ».

5. **Lot 6 (`product_save.py`) = appelants multiples.** Le domaine décide la transaction ;
   la sortir oblige à mettre à jour TOUS les appelants (web + api). Risque modéré
   (imports/appels seulement), mais couverture nécessaire. Opus justifié.

6. **Fichiers d'apparence uploadés / validations en amont.** Beaucoup de routes lisent un
   fichier en `await upload.read()` (async) puis committent : garder la **lecture async +
   la validation qui produit une réponse** en présentation, passer au cas d'usage les
   données DÉJÀ lues/validées (fait pour la fiche publique et la procédure QC PDF en vague 2).

## Hypothèses actives

- Docker/MariaDB testcontainers **instable** dans l'environnement local (skips fréquents,
  timeouts de conteneur) → **la CI GitHub est le vrai juge** ; en local, viser « 0 failed »
  et accepter des `skipped` conteneurs.
- Le worktree neuf n'a pas de `.venv` : réutiliser `D:/New project/.venv/Scripts/python.exe`
  (l'`import app` résout bien vers le worktree depuis son cwd — vérifié en vague 2).
- Ruff : **baseline 0** attendue (les 4 erreurs reportlab historiques ont disparu de `main`).

## Choix de modèle (SKILL §4.1) — d'accord avec la fiche §6

- Lots **2 / 4 / 5** : transpositions mécaniques du pattern vague 2 → **Sonnet 5** suffit et va vite.
- Lot **3** (contrat APK figé, sémantique batch) : **Opus 4.8**, réflexion étendue.
- Lot **6** (domaine, appelants multiples) : **Opus 4.8**.
- Lot **1** (sentinelles) : Sonnet 5, mais SOIGNER l'allowlist (c'est le verrou anti-régression).
- Instance unique sans switch : **Opus 4.8 partout** = choix sûr. Jamais Haiku.

## Questions réellement bloquantes

- **Préalable §0** (`mobile.py` supprimé de `main`) : la session PO indique que le fix est
  **déjà en cours** → Lots 0/1 lançables immédiatement ; **Lots 2+ à démarrer après le merge
  du fix** (sinon on refactore/verrouille du code mort et on rejoue les collisions au merge).

## Ce que la vague 2 a déjà livré (point de départ réel de V3)

`app/application/` contient désormais 9 modules éprouvés à réutiliser : **catalogue,
journaux, logistique, manufacturing, product, raccourcis, serials, settings, utilisateurs**.
Les routes web principales (referentiel, settings, product, users, auth, logs, shortcuts,
serial) sont à **0 `commit()`/`rollback()`**. Restent, côté web : `quality.py`, `admin.py`
(les 2 plus grosses routes — d'où leur report en V3), + tout `api/routes/**` + `product_save.py`.
```
Confiance finale de cette évaluation : élevée (retour d'expérience direct, même pattern).
```
