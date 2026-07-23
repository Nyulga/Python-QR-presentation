# Brief Lot Android D7 — release production 1.2.0

> Émis par la coordination mobile (Claude Fable 5) le 2026-07-23, après intégration de D5-C.
> Dernier lot de la mission D. **Il se scinde en deux parties de responsabilités distinctes**
> (§A exécuteur IA, §B propriétaire) : lire le §0 avant tout.
> Aucun secret / clé / URL réelle / mot de passe dans ce fichier ni dans un fichier tracké.

## 0. Nature du lot et partage des responsabilités (à lire en premier)

D7 n'est pas un lot « code fonctionnel » : c'est la **mise en production** de la 1.2. Deux blocs :

- **D7-a — préparation (EXÉCUTEUR IA, en session, revue + intégration comme D5-A/B/C).**
  Bump de version, notes de version, **matrice de recette device**, procédure de rollback, et
  **rejeu de toutes les preuves non-production** (dont la preuve que le build refuse une release
  sans configuration prod). Aucun secret manipulé. Commit local, arrêt sur « Revue D7-a ».

- **D7-b — release réelle + recette (PROPRIÉTAIRE UNIQUEMENT, hors session, hors dépôt).**
  Génération/sauvegarde du keystore, fourniture de l'URL HTTPS de production et de l'identité de
  signature, `assembleRelease` signé, `aapt`/`apksigner`/SHA-256, puis **recette physique sur
  téléphone** en déroulant la matrice de D7-a. **L'exécuteur IA ne réalise JAMAIS ce bloc** : il ne
  génère pas de keystore, ne saisit pas de mot de passe, ne détient pas l'URL prod, ne signe pas la
  release. Ces actions sont réservées au propriétaire (secrets + device réel).

**Modèle / effort recommandés pour D7-a : Claude Opus 4.8, effort medium.** Le changement de code se
réduit au bump de version ; l'essentiel est de la documentation exacte (matrice de recette, rollback)
et le rejeu de preuves existantes — pas de nouvelle logique algorithmique. Passer en `high` seulement
si un point de la chaîne de signature/gate de release paraît ambigu (sinon escalader au coordinateur).

## 1. État de départ (vérifié le 2026-07-23)

- **Tip distant `hardening/mobile-production-1.2` = `cb2a9b7`** (D5-C intégré). Toute la chaîne
  scanner universel (individuel D5-B + lot D5-C) est en place.
- `mobile-android/app/build.gradle.kts` : `versionCode = 103`, `versionName = "1.1.2"`,
  `minSdk = 23`, `targetSdk = 35`, `compileSdk = 35`.
- Variantes : `debug`, `ultraDebug` (démo offline), `ciProof` (preuve R8, signée clé debug,
  non-production), `intranetRelease` (non-production), `release` (**production réelle**).
- **Gate de release déjà en place** : la tâche Gradle `validateProductionConfiguration`
  (`ProductionConfigurationValidator`) est branchée sur toute tâche exigeant la config de production
  et **refuse** une release sans URL TLS réelle + identité de signature externe. La configuration
  prod est injectée hors dépôt via `production.properties` (racine, gitignoré) **ou** les variables
  d'environnement : `APSYS_PROD_API_BASE_URL`, `APSYS_PROD_KEYSTORE_PATH`,
  `APSYS_PROD_KEYSTORE_PASSWORD`, `APSYS_PROD_KEY_ALIAS`, `APSYS_PROD_KEY_PASSWORD`.
- Base de preuves D5-C : **1425/1425 JVM** (4×353 + buildSrc 13), lint 0 erreur / 4 avertissements
  D2, MainActivity 1571 lignes.

## 2. Mise en place D7-a (exécuteur IA)

1. `git fetch origin` depuis le tronc `D:\New project` (jamais de `git switch` sur le tronc).
2. Worktree neuf : `git worktree add "D:\New project\worktrees\claude-d7-release" -b claude/android-d7-release cb2a9b7` — parent exact **`cb2a9b7`**.
3. Recopier `local.properties` du tronc dans `mobile-android/` (gitignoré — vérifier `git check-ignore`).
4. Builds/preuves via **processus détachés WMI** (JDK 17 Temurin, `--offline`, Kotlin `in-process`).
5. Ne toucher à aucun worktree existant. Jamais de `docker stop`/`rm` par filtre global.

## 3. Périmètre D7-a (ce que l'exécuteur IA fait)

1. **Bump de version** dans `mobile-android/app/build.gradle.kts` : `versionName = "1.2.0"`,
   `versionCode = 104` (valeur proposée ; le propriétaire tranche la valeur finale — la mentionner
   comme « à confirmer PO » dans la note de livraison). Aligner tout `README_VERSION.txt` /
   `README.md` mobile qui porte la version, selon la convention Codex existante.
2. **Notes de version 1.2.0** (`mobile-android/docs/` ou CHANGELOG mobile existant) : synthèse
   fonctionnelle du passage 1.1.2 → 1.2.0 (scanner universel unique, routage `next_action`,
   Retour SAV, lot universel tout-ou-rien + idempotence), en **français**, sans secret ni URL.
3. **Matrice de recette device** `mobile-android/docs/D7_RECETTE_DEVICE_1_2_0.md` : tableau de
   scénarios à dérouler par le propriétaire sur téléphone réel (cf. §4 ci-dessous pour le contenu
   minimal). C'est le livrable central de D7-a : il doit être exhaustif, non ambigu, et cocher
   explicitement les **9 lignes de la table C4 §9** + le **parcours lot** + les cas de robustesse.
4. **Procédure de rollback** documentée (revenir à l'APK 1.1.2 vc103 précédent : réinstallation,
   compatibilité serveur, aucune migration mobile) dans le même doc ou un doc dédié.
5. **Rejeu des preuves non-production** (preuves que l'exécuteur PEUT produire sans secret) :
   - 4 variantes `testDebug/UltraDebug/CiProof/IntranetRelease UnitTest` `--rerun-tasks` + `buildSrc`
     (attendu : **1425/1425**, 0 échec, inchangé par le bump) ;
   - `lintDebug` 0 erreur (4 avertissements D2 connus) ;
   - `assembleCiProof` (R8) vert ; `assembleIntranetRelease` vert ;
   - **preuve du gate** : `assembleRelease` **SANS** configuration prod → doit **échouer** sur
     `validateProductionConfiguration` (« URL HTTPS de production absente »). C'est la preuve que la
     release ne peut pas partir non configurée ; l'exécuteur capture ce refus attendu, il ne le
     contourne pas.
   - `aapt dump badging` sur l'APK `ciProof` ou `intranetRelease` pour attester le nouveau
     `versionCode`/`versionName` (les seules variantes assemblables sans secret).
6. `git diff --check` vert, scan secrets/URL/IP sur le diff sans résultat, périmètre = version + docs
   (aucun code fonctionnel modifié ; si un ajustement de code s'avère nécessaire, s'arrêter et
   remonter au coordinateur — ce n'est plus D7-a).

**Fin D7-a** : commit local unique ciblé, **aucun push**, mise à jour STATUS mobile, puis arrêt avec
le récapitulatif (fichiers, SHA/parent, preuves, refus attendu de `assembleRelease`) et la demande
« **Prêt pour Revue D7-a** ».

## 4. Contenu minimal de la matrice de recette device (livrable de D7-a)

Le tableau doit couvrir, chaque ligne avec appareil/OS, résultat attendu, case à cocher :

- **Environnement** : Android 16 / API 36 (device SAV réel), + au moins un API bas (23) si dispo.
- **Table C4 §9, une ligne par état** : numéro inconnu (`new`), en corbeille (`trashed`), non affecté
  (`assign_product`), non conforme (`non_conforming`), expédié → fiche + **Retour SAV proposé**,
  fabriqué hors stock (`move_to_stock` avec **confirmation**), fabriqué en stock (`view_product`,
  pas de Retour SAV), fiche fin de fabrication (`manufacturing_sheet`), autre assigné
  (`quality_control`).
- **Retour SAV bout-en-bout** : produit expédié → confirmation → `batch/status` → statut SAV, +
  rejeu (même intention) confirmant l'absence de double application (idempotence).
- **Mode lot (D5-C)** : bascule « Mode lot », accumulation, lot homogène stock (tout-ou-rien
  appliqué), lot homogène Retour SAV, **lot mixte** (aucune mutation implicite, choix explicite),
  fallback serveur 1.1.2 (sans capacités batch), **survie rotation + mort du process** en cours de
  lot, conflit 409 → message de réconciliation.
- **Robustesse transverse** : réseau dégradé/indisponible, expiration de session, permission caméra
  refusée puis accordée, galerie/scan photo, TalkBack sur les écrans clés.
- **Non-régression** : login sans `NetworkOnMainThreadException` (D6-B), sauvegarde de scans hors
  ligne chiffrée (D6-B).

## 5. Bloc D7-b — release réelle + recette (PROPRIÉTAIRE, hors session)

Checklist à dérouler par le propriétaire, **hors dépôt et hors conversation** ; l'exécuteur IA ne
fait rien de ceci :

1. Générer un **keystore propriétaire neuf**, le **sauvegarder hors dépôt et hors conversation**
   (jamais versionné, jamais collé en chat).
2. Renseigner `production.properties` (racine, gitignoré) ou les variables d'environnement
   `APSYS_PROD_*` avec l'URL HTTPS de production réelle et l'identité de signature.
3. `assembleRelease` → APK **signé** de production ; vérifier `apksigner verify` (v1+v2),
   `aapt dump badging` (versionCode/Name 1.2.0), R8/lint, et calculer le **SHA-256**.
4. Installer sur le téléphone et **dérouler la matrice de recette** de D7-a jusqu'à sign-off.
5. En cas d'anomalie : consigner, et remonter un correctif comme lot séparé (nouvelle session IA).
6. Rollback documenté disponible (retour APK 1.1.2 vc103) si nécessaire.

## 6. Interdits (mission §8, + spécifiques D7)

Pas de Compose/WebView ; pas de push sans revue + GO PO ; pas de `git add -A` ; pas de
rebase/reset/force-push. **Spécifiques D7** : l'exécuteur IA ne génère PAS de keystore, ne saisit
AUCUN mot de passe, ne renseigne PAS `production.properties`, ne signe PAS la release, ne contourne
PAS `validateProductionConfiguration`, et ne colle aucune URL/clé/secret réel dans un fichier ou en
chat. Aucun APK, keystore ou secret versionné.

## 7. Prompt de démarrage à coller dans la session exécutrice (D7-a)

```text
Tu reprends la mission Android Innled QR, lot D7-a (préparation de la release 1.2.0).
Utilise Claude Opus 4.8, effort medium.

Lis SKILL.md, docs/ai/PROJECT_MEMORY.md, puis docs/ai/BRIEF_ANDROID_D7_RELEASE_1_2_0.md
(ton brief). Vérifie worktrees/branche/HEAD/parent avant tout : pars d'un worktree NEUF sur
cb2a9b7 (tip distant hardening/mobile-production-1.2), branche claude/android-d7-release.

Fais UNIQUEMENT le bloc D7-a du brief : bump versionName 1.2.0 / versionCode 104 (à confirmer PO),
notes de version, matrice de recette device (docs/D7_RECETTE_DEVICE_1_2_0.md couvrant les 9 lignes
C4 §9 + parcours lot + robustesse), procédure de rollback, puis rejoue les preuves non-production
(4 variantes + buildSrc, lint, assembleCiProof R8, assembleIntranetRelease) et surtout PROUVE que
assembleRelease REFUSE sans configuration prod (validateProductionConfiguration). Ne génère aucun
keystore, ne saisis aucun mot de passe, ne renseigne pas production.properties, ne signe pas la
release, ne pousse rien. Termine avec les preuves et la demande « Prêt pour Revue D7-a ».
```
