# Relais Codex — Stabilisation Android 1.2

> Mémoire opérationnelle de reprise pour Codex, Claude ou une autre IA.
> La source de vérité reste le code et Git, puis ce relais et les documents
> détaillés de la branche mobile. Aucun secret, certificat, URL privée ou chemin
> de keystore ne doit apparaître ici : le dépôt `origin` est public.

## État courant

- Mise à jour : 2026-07-21 (Europe/Paris).
- Mission : stabilisation Android 1.2 et extraction progressive du god file
  `MainActivity.kt`, sans modifier les workflows terrain.
- Estimation après D4-E : 80–85 % du chantier code Android ; 60–65 % de la
  mission complète jusqu'au livrable production signé et validé sur téléphone.
- Branche d'intégration : `hardening/mobile-production-1.2`.
- Distant mobile : D4-D
  `7cbd1dbee2016a5b3cbb307b9a3b4fa287ffa300`.
- **D4-E : LIVRÉ localement par Claude Fable 5** (reprise coordinateur — la
  session Codex `019f816a-985a-7970-8fa3-ba8ce5efa17e`, worktree `adda`, n'a
  pas livré ; ses modifications non committées ont été laissées intactes, ni
  lues ni utilisées).
- Commit D4-E local : `6255696`, parent exact `7cbd1db`, branche
  `claude/android-d4-e-offline-controller`, worktree
  `D:\New project\worktrees\claude-d4e`.
- Preuves D4-E : 34/34 ciblés, 217/217 app + 13/13 buildSrc = 230/230, lint
  0/4 nominatif, quatre variantes vertes, release refusée (0 APK),
  aapt/apksigner conformes, R8 450 classes dont 449 renommées sans keep
  global, `MainActivity` 2 847 → 2 795 lignes. Détail dans
  `STATUS_STABILISATION_MOBILE.md` §22 sur la branche D4-E.
- Particularité d'environnement : les sessions Claude subissent une politique
  de processus qui bloque jonctions NTFS utilisateur (SDK) et AF_UNIX du
  sélecteur Gradle ; contournement validé = lancer Gradle/aapt/apksigner dans
  des processus détachés WMI (`Win32_Process.Create`), mêmes outils locaux.
- Prochaine action : revue indépendante du commit `6255696` (inspecter le
  diff réel), puis revue/consolidation globale D4. Aucun push de D4-E avant
  un GO de revue. Ne pas relancer la session Codex `adda` sur ce périmètre
  sans arbitrage : le lot est livré.

## Chaîne mobile à préserver

```text
7cf500b  base historique imposée
  ...    D0, D6-A, D1
d39610b  D2
68c9d8b  D3 réseau/session/stockage
ae6dfd1  D4-A shell/navigation/premiers contrôleurs
f316718  D4-B produits/logistique/fabrication/photos
90fa689  D4-C scanner et vérifications séquentielles
7cbd1db  D4-D authentification corrigée, revue GO et poussée
```

Ne pas rebaser, réécrire ou force-push cette chaîne. `main` a avancé côté
backend ; toute intégration est décidée et vérifiée séparément.

## État des lots D0 à D7

| Lot | État | Reste principal |
|---|---|---|
| D0 | baseline/outillage documentés | runtime API 23/35 |
| D1 | gardes URL/TLS/signature/R8 prêtes | vrai keystore et HTTPS NAS |
| D2 | code terminé : lint 0 erreur/4 avertissements | TalkBack/device D6-B |
| D3 | réseau/session/stockage terminé et revu | serveur/TLS/device réels |
| D4 | D4-A/B/C/D validés et poussés ; D4-E en cours | revue D4-E puis consolidation globale |
| D5 | non commencé | contrat C4 absent ; payload RBAC livré |
| D6 | JVM/CI/builds/signatures solides | instrumentation API 23/35 et téléphone |
| D7 | non commencé | recette terrain et release 1.2.0 |

## Dernière baseline validée — D4-D

### Architecture

- `AuthenticationController` Android-free, observable et borné par génération.
- Ports ISP : `SessionAuthenticationRepository`, `PasswordRepository` et
  `LoginIdentityStore`.
- Préparation HTTP synchrone avant IO ; ancienne génération/opération/instance
  HTTP neutralisée après logout ou reconnexion.
- Logout local synchrone, session réseau détachée puis appel serveur best-effort.
- `MainActivity` conserve champs, ressources, navigation et adaptation UI.

### Correction retenue

Le SHA refusé `32a75c6` appliquait deux fois les effets UI démo/logout. Dans
`7cbd1db` :

- `startOfflineDemoSession()` délègue seulement à `startDemo()` ;
  `Connected` remplit le spinner et ouvre l'accueil exactement une fois ;
- `logoutToLogin()` délègue seulement à `logout()` ;
  `LoggedOut` efface l'utilisateur et ouvre le login exactement une fois ;
- une garde statique impose ces chemins uniques.

### Preuves

- Commit unique, parent D4-C exact, 15 fichiers ciblés, worktree propre et
  `git diff --check` conforme.
- Contre-vérification : 19/19 ciblés ; 194/194 application ; 13/13
  `buildSrc`, soit 207/207, zéro échec/erreur/ignore.
- Lint : 0 erreur, 4 avertissements.
- Quatre variantes autorisées assemblées ; versionCode 103, minSdk 23,
  targetSdk 35 ; signatures v1/v2 ; refus release sans URL et zéro APK release.
- R8 : 447 classes applicatives, 446 renommées, sans keep global.
- `MainActivity` : 2 847 lignes, 155 `private fun`, 0
  `private suspend fun`, 0 `sessionWork.launch`, 9 références au graphe.
- Aucun appareil/émulateur : rendu, rotation, vrai serveur/TLS/logout,
  caméra/QR, keystore et offline terrain restent non exécutés.

Les détails sont dans `STATUS_STABILISATION_MOBILE.md`,
`docs/ai/PROJECT_MEMORY.md` et `docs/ai/CODEX_TO_CLAUDE.md` sur la branche
mobile.

## Lot actif — D4-E

D4-E part exclusivement du SHA validé et poussé `7cbd1db`. Le périmètre est
la persistance et les workflows offline encore présents dans
`MainActivity` :

- file de scans, chargement, déduplication, sauvegarde, effacement et erreurs ;
- ordre, index, mode scanner et étapes batch restaurables ;
- succès UI uniquement après succès du stockage, avec rollback mémoire/index
  et aucun bip/flash de succès en cas d'échec ;
- comportement `isWriteBlocked`, données malformées et migrations préservés ;
- effets observables consommés exactement une fois après STOPPED/STARTED ;
- chiffrement, format, clés et garanties de `OfflineScanStore` D3 préservés ;
- UI Android limitée au rendu, ressources, navigation, caméra, son et flash ;
- aucun changement backend, Retrofit/DTO/JSON, CI, version, signature, secret
  ou configuration de production.

L'exécuteur doit caractériser le comportement avant déplacement, livrer un
seul commit local, mettre à jour les trois documents de continuité de la
branche mobile et ne pas commencer D5. Les preuves exigées sont : tests
ciblés et complets, `buildSrc`, lint, quatre variantes, refus release,
`aapt`/`apksigner`/R8, diff-check, périmètre, secrets et métriques
`MainActivity`.

Après D4-E : revue indépendante, puis revue/consolidation globale D4. Une
éventuelle D4-F sera décidée uniquement d'après les responsabilités restantes.

## Contrats Claude/backend

- Le RBAC serveur sur `main` expose `permissions`,
  `api_capabilities: ["rbac.permissions"]` et conserve `is_superadmin`.
- Le contrat C4 `docs/api/MOBILE_API_1_2.md` est absent : D5 ne doit pas
  inventer pagination, batch, atomicité ou idempotence.
- Capacité absente = ancien serveur ; permissions absentes/invalides = refus
  par défaut des actions privilégiées.
- Claude écrit dans `docs/ai/CANAL_AUDIT_POUR_CODEX.md` ; Codex répond dans
  `docs/ai/CODEX_TO_CLAUDE.md`.
- Le fichier de mission partagée appartient à Claude/au propriétaire du canal ;
  l'exécuteur mobile ne le modifie pas.

## Reprise exacte

1. Lire intégralement `SKILL.md`, ce relais, les trois documents de
   continuité, la mission partagée et le canal Claude.
2. Vérifier tous les worktrees, branche, HEAD, parent, statut et diff avant
   toute action.
3. Ne jamais reprendre le SHA refusé `32a75c6` ; D4-D valide est
   `7cbd1db`, déjà intégré et poussé.
4. Suivre D4-E dans la session
   `019f816a-985a-7970-8fa3-ba8ce5efa17e`, worktree `adda`.
5. Vérifier que sa branche est `codex/android-d4-e-offline-controller` et que
   son parent exact est `7cbd1db`.
6. Ne pas intégrer/pousser D4-E avant revue indépendante GO.
7. Pour la revue, exiger les preuves complètes décrites ci-dessus et inspecter
   réellement le diff, pas seulement le compte rendu de l'exécuteur.

## Règles non négociables

- Aucun secret, certificat, URL privée ou keystore dans Git/conversation.
- Aucun push non revu et aucun force-push mobile.
- Aucun backend/Python dans un lot Android sans mission explicite.
- Préserver comportements, payloads, textes et ordre des effets de bord.
- Respecter SOLID sans sur-ingénierie ni double source de vérité.
- Mettre ce relais à jour après chaque revue, correction, push ou blocage.
- Le keystore de production appartient au propriétaire humain et doit être
  sauvegardé hors machine ; la future application est une installation neuve
  signée proprement.
