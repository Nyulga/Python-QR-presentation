# Brief exécuteur — Lot Android D5-B : scanner universel individuel

> Émis par la coordination mobile (Claude Fable 5) le 2026-07-23, après intégration de D5-A.
> Session exécutrice dédiée, **modèle recommandé : Claude Opus 4.8, effort high**
> (aligné mission §9 ; si le lot accroche durablement sur les zones gardées de
> `MainActivity`/navigation, remonter au coordinateur plutôt que de forcer).
> Aucun secret / IP / domaine réel dans ce fichier ni dans le lot.

## 1. Contexte et état de départ (vérifié le 2026-07-23)

- **Tip distant `hardening/mobile-production-1.2` = `1d9954a`** (D5-A intégré : fondations du
  contrat 1.2 — session `permissions`/`api_capabilities`/`is_superadmin`, DTO batch,
  `MobileErrorCode`/`MobileBatchStatus`/`MobileHttpHeader`, `BatchApi` Retrofit ciblé avec
  `Idempotency-Key` optionnel, `ScannerAuthorizationPolicy` pure refus-par-défaut).
- Base de tests : **1189/1189 JVM** (4 variantes × 294 + buildSrc 13), lint 0 erreur /
  4 avertissements D2 connus, `MainActivity.kt` = 1291 lignes.
- Sources de vérité, dans l'ordre : `SKILL.md`, `docs/ai/PROJECT_MEMORY.md`,
  `docs/ai/missions/MISSION_ANDROID_D5_SCANNER_UNIVERSEL.md` (ce brief exécute son lot D5-B),
  `docs/api/MOBILE_API_1_2.md` (contrat C4 — table de routage §9), `docs/ai/CODEX_MOBILE_RELAIS.md`.

## 2. Mise en place (obligatoire, dans cet ordre)

1. `git fetch origin` depuis le tronc `D:\New project` (JAMAIS de `git switch` sur le tronc).
2. Worktree neuf : `git worktree add "D:\New project\worktrees\claude-d5b-scanner" -b claude/android-d5-b-universal-scanner 1d9954a` — parent exact **`1d9954a`**, rien d'autre.
3. Recopier `local.properties` du tronc vers `mobile-android/` du worktree (gitignoré — vérifier `git check-ignore`).
4. Builds/tests via **processus détachés WMI** (voir PROJECT_MEMORY : AF_UNIX + jonctions NTFS bloqués dans l'arbre Claude) ; JDK 17 Temurin, `--offline`, Kotlin `in-process`.
5. Ne PAS toucher aux worktrees existants (`claude-d5a-contract`, `codex-d6b-physical-crash`, `claude-d6b-runtime`, `claude-d4*`, worktrees Codex). Jamais de `docker stop`/`rm` par filtre global.

## 3. Périmètre D5-B (mission §6, décision PO scanner universel)

Objectif : **supprimer le choix préalable Production/Logistique** et router un **scan individuel**
depuis un écran scanner unique, piloté par le serveur.

À livrer :
- **Entrée scanner unique** dans la navigation (l'onglet/bouton Scanner ouvre directement la caméra).
- **Suppression de `SCANNER_MODE_PICKER` de l'UX** et des branches métier qui dépendent d'un choix
  préalable. Sites connus au tip `1d9954a` :
  - `navigation/AppNavigationViewModel.kt:21` (valeur d'enum `NativeRoute`),
  - `navigation/NativeScreenFrame.kt:60` (`showNative(SCANNER_MODE_PICKER)`),
  - `MainActivity.kt:774` (restauration) et `MainActivity.kt:783` (`screenRouter.showScannerModePicker()`).
  - ⚠️ **Piège restauration** : le correctif D6-B (`f30c2fb`) a précisément réparé la restauration
    de `SCANNER_MODE_PICKER` (écran partagé démo/production via `DemoScreenPresenter.restore()`).
    En supprimant le picker, traiter la restauration d'un état sauvegardé antérieur (rotation /
    process recreation avec l'ancienne route persistée) : retomber proprement sur le scanner
    unique ou l'accueil, jamais de crash. Le mode démo (ultraDebug) doit garder un parcours cohérent.
- **Après scan** : résumé produit/état/emplacement + accès consultation/historique (lecture sûre).
- **Mapping exhaustif de `next_action`** (table C4 §9 : `assign_product`, `non_conforming`,
  `view_product`, `move_to_stock`, `manufacturing_sheet`, `quality_control`) vers les contrôleurs
  existants — AUCUNE règle métier déduite d'un libellé français ou d'un statut local.
- **Confirmation explicite avant toute mutation** ; lire un QR ne déclenche jamais seul une
  opération irréversible.
- **Action secondaire « Retour SAV »** uniquement si TOUT concorde via
  `ScannerAuthorizationPolicy.canOfferReturnSav(secondaryActions)` (capacités `scan.return_sav`
  + `batch.status_transition` + marqueur serveur + permission `scan.utiliser`) ; motif optionnel,
  confirmation, clé d'idempotence via `shouldSendIdempotencyKey()` (UUID, en-tête omis sinon).
  L'appel passe par `BatchApi.batchStatus(target="return_sav")` (D5-A, hors façade).
- **Action inconnue ou contexte incomplet = consultation sûre, aucun effet** (refus par défaut).
- Serveur 1.1.2 (capacités absentes) : le scan individuel continue de fonctionner via les
  routes historiques — aucun appel batch, aucune promesse d'action non annoncée.

**HORS périmètre D5-B** (ne pas entamer) : lots multi-scans/`batch/scan/check`/reprise-robustesse
(= D5-C), release/keystore/URL prod (= D7), tout backend/Python, pagination produits.

## 4. Architecture attendue (mission §5)

- Routeur/décideur **pur** (sans Android) : contexte serveur → destination + actions affichables ;
  testable en JVM. Pas de « UniversalScannerManager » god-object.
- Contrôleur d'application du scanner universel lié à la génération de session
  (`SessionBoundController`, comme les 6 contrôleurs D4).
- DTO déjà livrés en D5-A — ne pas les dupliquer ; parsing des réponses batch via la frontière
  existante (`MobileApiResponseReader`), erreurs via `MobileErrorCode`.
- Renderers/binders Views dédiés (package `binding`/`navigation` D4-F/G) ; `MainActivity` reste
  composition/délégation/rendu/navigation. Toute variation de son nombre de lignes se justifie
  dans STATUS (§7 mission).
- Gardes D3/D4/D4-B→G/D4F1-F3/D6-B : re-pointer à l'emplacement cible SANS affaiblissement si un
  déplacement l'exige ; aucune suppression de garde.

## 5. Interdits (mission §8, rappel dur)

Pas de Compose ni WebView ; pas de mutation au simple décodage d'un QR ; pas de gros refactor
opportuniste ; pas de rebase/reset/force-push ; pas de `git add -A` ; **aucun push** ; aucun
APK/keystore/secret versionné ; pas de règle métier locale déduite d'un libellé.

⚠️ La branche code n'a PAS l'arbre `docs/ai/` de main : le commit D5-B = **code + tests +
docs de la branche mobile (`STATUS_STABILISATION_MOBILE.md`, §D5-B) SEULS**. Les MAJ
relais/PROJECT_MEMORY/canal se feront **sur main à l'intégration** (coordinateur).

## 6. Preuves exigées à la livraison (mission §7)

- `git status` propre, branche/HEAD/parent exacts (`parent = 1d9954a`), diff exact commenté ;
- tests ciblés nouveaux + **4 variantes complètes** (`testDebug/UltraDebug/CiProof/IntranetRelease
  UnitTest`, `--rerun-tasks`) + `buildSrc` 13/13 — zéro échec ;
- `lintDebug` 0 erreur (avertissements D2 connus uniquement, aucun nouveau) ;
- 4 assemblages non-production verts dont **R8 `ciProof`** ; `assembleRelease` refusé (URL prod absente) ;
- `git diff --check` vert ; scan secrets/IP/domaines sur le diff sans résultat ;
- métriques `MainActivity` avant/après + justification ;
- scénario prouvé par tests JVM : **un produit de chaque ligne de la table C4 §9 suit le bon
  parcours depuis le même écran** (critère de sortie du lot), + restauration ancienne route picker.

**Fin de session** : commit local unique strictement ciblé, AUCUN push, mise à jour STATUS §D5-B,
puis s'arrêter avec le récapitulatif (fichiers, SHA/parent, preuves, risques résiduels) et la
demande « **Prêt pour Revue D5-B** ».

## 7. Prompt de démarrage à coller dans la session exécutrice

```text
Tu reprends la mission Android Innled QR, lot D5-B (scanner universel individuel).
Utilise Claude Opus 4.8 avec effort high.

Lis intégralement SKILL.md, docs/ai/PROJECT_MEMORY.md, puis
docs/ai/BRIEF_ANDROID_D5B_SCANNER_UNIVERSEL.md (ton brief exécutable) et son cadre
docs/ai/missions/MISSION_ANDROID_D5_SCANNER_UNIVERSEL.md ; le contrat est
docs/api/MOBILE_API_1_2.md (§9 = table de routage). Vérifie worktrees/branche/HEAD/parent
avant tout : tu pars d'un worktree NEUF sur 1d9954a (tip distant
hardening/mobile-production-1.2), branche claude/android-d5-b-universal-scanner.

Exécute strictement le périmètre D5-B du brief : entrée scanner unique, suppression de
SCANNER_MODE_PICKER (attention à la restauration d'état et au mode démo), mapping exhaustif
de next_action, confirmation avant mutation, Retour SAV via la politique D5-A, refus par
défaut. Ne touche à aucun backend/Python, n'entame pas D5-C, ne pousse rien.
Termine avec les preuves du §6 du brief et la demande « Prêt pour Revue D5-B ».
```
