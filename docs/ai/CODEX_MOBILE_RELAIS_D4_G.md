# Addendum de relais mobile — D4-F3 revu, D4-G ouvert

> Mise à jour : 2026-07-22. Ce fichier complète et corrige la section « lot actif » de
> `docs/ai/CODEX_MOBILE_RELAIS.md`, qui s'arrête à l'ouverture de D4-F3. Il est destiné à
> Codex, Claude ou toute autre session de reprise. La source de vérité reste Git et le code.

## État vérifié

- Branche d'intégration distante : `origin/hardening/mobile-production-1.2` à D4-F2
  `7798cb81b667cd43998817f40d89014af9105a75`.
- D4-F3 local : `5f3d845c901037b8c37cdfa64191b682913cb183`, parent exact D4-F2,
  branche propre `claude/android-d4-f3-navigation-routing`, aucun distant ne contient ce SHA.
- Verdict coordinateur : **GO pour intégrer et pousser D4-F3**.
- Revue indépendante : diff D4-E→F3 inspecté ; 245/245 tests JVM ; lint 0 erreur/
  4 avertissements D2 ; debug, ultraDebug, intranetRelease et ciProof assemblées ; release
  sans URL HTTPS refusée et zéro APK release ; `aapt`, `apksigner`, R8, secrets, périmètre
  et `git diff --check` conformes.
- Deux échecs Gradle intermédiaires provenaient de verrous Windows sur `R.jar` puis
  `resources.txt` pendant des lectures concurrentes. Les variantes concernées ont réussi
  après relance isolée ; aucune erreur source n'a subsisté.
- Aucun appareil ou émulateur ADB : runtime Android réel toujours réservé à D6-B.

## Décision de clôture

D4-F3 est correct, mais **D4 reste ouvert pour un dernier lot D4-G**. Il ne s'agit pas de
corriger une régression de Claude : il s'agit de satisfaire complètement la demande PO
SOLID et anti-god-file.

Reliquats confirmés :

- décisions du workflow de lot et filtrage des séries encore dans `MainActivity` ;
- boucle de construction des cellules du tableau encore dans l'Activity ;
- `NativeScreenRouter` fonctionnel mais couplé à 22 dépendances.

La fiche exécutable et les critères complets sont dans :

`docs/ai/missions/MISSION_ANDROID_D4_G_FINALISATION_SOLID.md`

## Architecture D4-G arrêtée

1. `scan/BatchFlowPlanner` pur : transforme un snapshot de lot en décision testable,
   sans Android ni effet de bord.
2. `binding/BatchFlowBinder` : adapte cette décision vers les textes, boutons, dialogues,
   contrôleurs et navigation existants, dans le même ordre qu'avant.
3. `ui/SerialTablePresenter` : construit et rend les cellules hors de l'Activity.
4. `NativeScreenRouter` reste la façade centrale, mais délègue à quatre navigateurs ciblés :
   Atelier, Produit, Opérations et Administration.
5. Un `NativeScreenFrame` cohésif porte le cadre de chargement/navigation commun ; aucun
   objet générique `Dependencies`/`Context`/`Manager` ne doit masquer le couplage.
6. `ScanBatchViewModel` et `OfflineBatchController` restent les seules sources de vérité
   actuelles du lot.

Atterrissage attendu : `MainActivity` environ 1 100–1 220 lignes. Le critère réel est
l'absence de décision métier et de boucle de rendu dans l'Activity, pas la compression
artificielle du nombre de lignes.

## Agent conseillé

- Exécution : Claude Fable 5 pour continuité, ou Codex `gpt-5.6-sol` effort `xhigh`.
- Revue : session différente de l'exécuteur, effort `high` minimum.
- Un seul commit D4-G, aucun push avant revue indépendante GO.

## Prochaine action exacte

1. Intégrer/pousser D4-F3 sur `hardening/mobile-production-1.2`.
2. Créer un worktree D4-G depuis ce SHA exact.
3. Lire intégralement `SKILL.md`, ce fichier, la fiche D4-G et les trois documents de
   continuité de la branche mobile.
4. Implémenter d'abord `BatchFlowPlanner` et sa matrice de tests comportementaux.
5. Extraire le binder et le tableau, puis seulement découper le routeur.
6. Rejouer toutes les preuves Android et demander une revue indépendante avant push.

## Interdictions inchangées

- Aucun changement backend/Python, Retrofit/DTO/JSON, C4/RBAC, version, dépendance, CI,
  signature, certificat, secret ou configuration de production.
- Aucun rebase, reset, force-push ou modification directe de `main` par l'exécuteur Android.
- Aucun texte, payload, route, transition observable ou ordre d'effet modifié sans arrêt et
  arbitrage coordinateur.
- Aucun résultat instrumenté déclaré sans appareil ou émulateur réellement utilisé.

