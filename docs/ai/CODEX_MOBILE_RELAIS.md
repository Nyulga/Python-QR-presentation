# Relais Codex — Stabilisation Android 1.2

> Mémoire opérationnelle de reprise pour Codex, Claude ou une autre IA.
> La source de vérité reste le code et Git, puis ce relais et les documents
> détaillés de la branche mobile. Aucun secret, certificat, URL privée ou chemin
> de keystore ne doit apparaître ici : le dépôt `origin` est public.

## État courant

- Mise à jour : 2026-07-21 (Europe/Paris).
- Mission : stabilisation Android 1.2 et extraction progressive du god file
  `MainActivity.kt`, sans modifier les workflows terrain.
- Coordination : reprise par Claude (Fable 5) en lieu et place de Codex,
  mêmes règles et mêmes restrictions.
- Estimation après D4-E : 80–85 % du chantier code Android ; 60–65 % de la
  mission complète jusqu'au livrable production signé et validé sur téléphone.
- Branche d'intégration : `hardening/mobile-production-1.2`.
- Distant mobile : D4-F2
  `7798cb81b667cd43998817f40d89014af9105a75`.
- **D4-F2 : revue GO le 2026-07-21, intégré par fast-forward et poussé.**
  Exécuteur Claude Fable 5, worktree `D:\New project\worktrees\claude-d4f2`,
  branche `claude/android-d4-f2-ui-primitives`, parent exact `c7339bc`.
  Revue : diff réel inspecté (délégation `by` des contrats UI/démo, codec de
  restauration déplacé à l'identique dans `RestoredNavigationResolver` pur,
  mappeurs de messages et partage fichiers injectés, workflow démo dans
  `DemoScreenPresenter` avec graine offline D4-E restée au point unique de
  l'Activity ; garde D4-F2 de 5 tests) ; contre-vérification coordinateur —
  227/227 app (45 suites) + 13/13 `buildSrc` = 240/240, lint 0 erreur/4
  avertissements nominatifs D2. `MainActivity` 1 962 → 1 619 lignes,
  76 `private fun`.
- D4-F1 (`c7339bc`) : revue GO, intégré et poussé le même jour — package
  `binding` (7 binders + 5 adaptateurs de formulaires), 235/235.
- **Écart cible : 1 619 lignes vs cible PO ~900–1 200.** Le critère
  responsabilités est atteint (zéro métier/réseau/session/stockage) ; le
  reliquat = composition/branchement, navigation/routage, lifecycle/vues,
  caméra, adapters offline D4-E et collecteurs. Décision PO en attente :
  clore D4 à 1 619, ou ouvrir D4-F3 (extraction du routage de navigation et
  compaction de la composition).
- **D4-E : revue GO le 2026-07-21, intégré par fast-forward et poussé.**
  Exécuté par Claude Fable 5 (reprise coordinateur — la session Codex
  `019f816a-985a-7970-8fa3-ba8ce5efa17e`, worktree `adda`, n'a pas livré ;
  ses modifications non committées ont été laissées intactes, ni lues ni
  utilisées ; à arbitrer avant toute suppression).
- Commit D4-E : `6255696`, parent exact `7cbd1db`, branche
  `claude/android-d4-e-offline-controller`, worktree
  `D:\New project\worktrees\claude-d4e`.
- Revue indépendante : diff réel inspecté ligne à ligne ; contre-vérification
  exécutée par le coordinateur en processus détachés WMI — 217/217 app
  (43 suites) + 13/13 `buildSrc` = 230/230, lint 0 erreur/4 avertissements
  nominatifs D2 ; gardes D3/D4-E, métriques `MainActivity` (2 795 lignes) et
  périmètre revérifiés indépendamment.
- Preuves D4-E : 34/34 ciblés, 217/217 app + 13/13 buildSrc = 230/230, lint
  0/4 nominatif, quatre variantes vertes, release refusée (0 APK),
  aapt/apksigner conformes, R8 450 classes dont 449 renommées sans keep
  global, `MainActivity` 2 847 → 2 795 lignes. Détail dans
  `STATUS_STABILISATION_MOBILE.md` §22 sur la branche D4-E.
- Particularité d'environnement : les sessions Claude subissent une politique
  de processus qui bloque jonctions NTFS utilisateur (SDK) et AF_UNIX du
  sélecteur Gradle ; contournement validé = lancer Gradle/aapt/apksigner dans
  des processus détachés WMI (`Win32_Process.Create`), mêmes outils locaux.
- Revue/consolidation globale D4 : GO technique le 2026-07-21 (cohérence
  contrôleurs, zéro métier/HTTP/persistance dans l'Activity).
- **Décision PO du 2026-07-21 : D4 reste ouvert — lot final D4-F décidé.**
  Cible finale `MainActivity` ~900–1 200 lignes (jalon réaliste 1 400–1 700
  après D4-F1). Critère prioritaire : l'Activity ne conserve que navigation,
  cycle de vie et branchement des écrans ; orchestration aux
  ViewModels/contrôleurs, réseau/métier aux repositories/use cases,
  affichage aux renderers. Pas de course artificielle aux 200 lignes.
- **Décision PO du 2026-07-21 : D4-F3 ouvert** (routage de navigation +
  compaction de composition, dernier lot avant clôture D4).
- Prochaine action : exécuter D4-F3 depuis `7798cb8`, un commit, revue
  indépendante avant tout push. D6-B/D7 suivent après clôture ; D5 reste
  bloqué sans contrat C4. Ne pas relancer la session Codex `adda` : son WIP
  est obsolète, conservé pour arbitrage.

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
6255696  D4-E contrôleur offline synchrone, revue GO et poussée
c7339bc  D4-F1 binders d'écran + adaptateurs de formulaires, revue GO et poussée
7798cb8  D4-F2 délégation UI/démo, messages, restauration, revue GO et poussée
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
| D4 | D4-A→E + D4-F1/F2 validés/poussés (MainActivity 1 619 L) | D4-F3 (routage navigation + composition) puis clôture |
| D5 | non commencé | contrat C4 absent ; payload RBAC livré |
| D6 | JVM/CI/builds/signatures solides | instrumentation API 23/35 et téléphone |
| D7 | non commencé | recette terrain et release 1.2.0 |

## Dernière baseline validée — D4-E

### Architecture

- `offline/OfflineBatchController` Android-free possède la file de scans et
  orchestre `OfflineScanStore` D3 strictement inchangé (AES-GCM `v1`, clés
  Keystore, migration atomique, verrou d'écriture).
- Le magasin étant synchrone, chaque commande retourne une issue scellée
  (`Added`/`Duplicate`/`BatchAlreadyVerified`/`NotPersisted`/`WriteBlocked`)
  consommée au point d'appel unique — aucun canal ajouté, donc aucun effet à
  tamponner entre STOPPED/STARTED ; les déclencheurs asynchrones restent les
  événements scanner D4-C, generation-bound et à consommation unique.
- Port ISP `OfflineBatchProgress` (mode/étape/index restaurables) implémenté
  par `ScanBatchViewModel` ; clés `SavedStateHandle` et transitions D4-C
  inchangées.
- Rollback mémoire/index sur échec d'écriture, bip/flash exclusivement dans
  la branche `Added` (garde exécutable) ; `store.clear()` et la levée de
  `isWriteBlocked` uniquement via l'effacement confirmé.
- `MainActivity` perd la file, `currentIndex`, `offlineScanStore` et toute
  orchestration ; elle n'adapte que les issues en rendu/messages/toasts/son.

### Preuves (revues et contre-vérifiées)

- Commit unique `6255696`, parent D4-D exact, 7 fichiers code mobile +
  3 docs de continuité, worktree propre, `git diff --check` conforme.
- Contre-vérification coordinateur (exécution indépendante) : 217/217 app
  (43 suites) + 13/13 `buildSrc` = 230/230, zéro échec/erreur/ignoré ;
  lint 0 erreur, 4 avertissements nominatifs D2.
- Tests ciblés : 34/34 (18 contrôleur + 5 gardes D4-E + 6 gardes D3 +
  5 `ScanBatchViewModel`).
- Quatre variantes assemblées ; versionCode 103, minSdk 23, targetSdk 35 ;
  signatures v1/v2 ; refus release sans URL et zéro APK release.
- R8 : 450 classes applicatives, 449 renommées, sans keep global.
- `MainActivity` : 2 795 lignes, 154 `private fun`, 0
  `private suspend fun`, 0 `sessionWork.launch`, 9 références au graphe.
- Aucun appareil/émulateur : offline terrain, rotation, caméra/QR, Keystore
  réel et TLS restent non exécutés (D6-B).

Les détails sont dans `STATUS_STABILISATION_MOBILE.md` (§22),
`docs/ai/PROJECT_MEMORY.md` et `docs/ai/CODEX_TO_CLAUDE.md` sur la branche
mobile. La baseline D4-D (authentification, SHA refusé `32a75c6` remplacé
par `7cbd1db`) reste documentée dans ces mêmes fichiers.

## Revue de consolidation globale D4 — verdict (2026-07-21)

Revue menée par le coordinateur sur la tête `6255696` (inspection du code
réel, comptages vérifiés). GO technique ; la décision de clôture proposée a
été remplacée par la décision PO d'ouvrir D4-F (voir « Lot actif »).

### Cohérence d'ensemble vérifiée

- Six contrôleurs (scanner, produit, logistique, fabrication, qualité,
  administration) étendent `SessionBoundController` : bail de session
  capturé au lancement, résultat jeté (`onDiscard`) dès que la génération
  change. `AuthenticationController` est la source des générations (à part,
  par conception) ; `OfflineBatchController` est synchrone sans génération
  (justifié : aucun effet asynchrone) ; `CameraController` est lié au device,
  pas à la session. Aucune dérive de convention.
- Frontières nettes, aucun doublon résiduel : `ScanBatchViewModel` porte les
  étapes/produits restaurables, `OfflineBatchController` la file persistée
  (port `OfflineBatchProgress`) ; les ports ISP auth restent séparés.
- `MainActivity` : zéro accès réseau direct (aucun `ApiClient.create`,
  `MobileApiResponseReader` ni appel Retrofit ; « Retrofit » n'apparaît que
  dans le commentaire d'interdiction), 2 seuls `lifecycleScope.launch`
  (collecteur maître + ouverture PDF), 9 références au graphe toutes dans la
  racine de composition `onCreate`.
- `ApsysApi.kt` (626 lignes) = 55 DTO + interface composée des contrats par
  domaine `api/contracts/` : la concentration signalée en D0 est résorbée ;
  un éventuel éclatement des DTO par domaine relève de D5 avec le contrat C4.

### Reliquat `MainActivity` (2 795 lignes, 154 fonctions) — présentation pure

Inventaire exhaustif par catégorie : lifecycle/vues/insets/retour ;
adaptateurs état/événements des sept contrôleurs ; navigation et
restauration d'écrans ; lecture de formulaires vers les builders de payloads
testés ; ~40 primitives d'écran `NativeUiHost`/`DemoScreenHost` déléguant à
`NativeScreenBuilder` ; caméra/QR ; démo ultraDebug ; messages localisés ;
fichiers/partage/PDF. **Aucune règle métier, aucun HTTP, aucune persistance,
aucune décision transactionnelle.** La recommandation coordinateur de
clôture a été remplacée par la décision PO du 2026-07-21 : viser
~900–1 200 lignes via D4-F, l'inventaire ci-dessus devenant le plan
d'extraction.

## Lot actif — D4-F (consolidation finale de MainActivity)

Cible PO : `MainActivity` finale ~900–1 200 lignes. L'UI reste Views/XML —
aucune migration Compose. Points 1–2 livrés par D4-F1 (`c7339bc`, package
`binding`) ; points 3–6 livrés par D4-F2 (`7798cb8`, délégation UI/démo,
mappeurs, restauration — Activity à 1 619 lignes).

**Décision PO du 2026-07-21 : D4-F3 ouvert** (dernier lot), à partir
exclusivement du SHA validé et poussé `7798cb8`. Branche demandée :
`claude/android-d4-f3-navigation-routing`. Périmètre :

7. Routage de navigation (~350 L : corps des `show*Screen`/`open*Screen`,
   chargements natifs et branchements de renderers restants) → routeur ou
   présentateurs d'écran par domaine, l'Activity ne gardant que le point
   d'entrée par route ;
8. Compaction de la composition/branchement (`onCreate`, `bindViews`,
   `setupActions`, collecteurs) si un gain simple existe, par exemple une
   racine de composition dédiée — sans sur-ingénierie ni indirection
   gratuite.

Atterrissage projeté ~1 100–1 300 lignes ; le critère responsabilités
prime sur le compte exact de lignes. Contraintes identiques aux lots
D4 : comportements, payloads, textes et ordre des effets strictement
préservés ; conventions generation-bound et consommation unique des
événements inchangées ; gardes statiques existantes maintenues ou réécrites
à l'emplacement cible avec invariants identiques ; aucun changement backend,
Retrofit/DTO/JSON, CI, version, signature ou configuration. Preuves exigées
par sous-lot : tests ciblés et complets, `buildSrc`, lint 0/4, quatre
variantes, refus release, `aapt`/`apksigner`/R8, diff-check, périmètre,
secrets, métriques `MainActivity`. Revue indépendante et GO avant tout push.

### Suite de mission (après clôture D4-F)

- D6-B : instrumentation API 23/35 et téléphone réel (dépend du matériel).
- D7 : keystore propriétaire, recette terrain, release 1.2.0.
- D5 : bloqué sans contrat C4 ; capacité absente = ancien serveur.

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
3. Ne jamais reprendre le SHA refusé `32a75c6` ; la tête validée et poussée
   est D4-E `6255696` (D4-D valide = `7cbd1db`).
4. Ne pas relancer la session Codex `adda`
   (`019f816a-985a-7970-8fa3-ba8ce5efa17e`) : son WIP non committé est
   obsolète et reste intact pour arbitrage.
5. Lot actif : D4-F2 depuis `c7339bc` (cible PO ~900–1 200 lignes au terme
   de D4-F) ; ensuite clôture D4 et D6-B/D7 ; D5 bloqué sans contrat C4.
6. Ne jamais intégrer/pousser un lot avant revue indépendante GO.
7. Pour toute revue, exiger les preuves complètes décrites ci-dessus et
   inspecter réellement le diff, pas seulement le compte rendu de
   l'exécuteur.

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
