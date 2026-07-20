# Relais Codex — Stabilisation Android 1.2

> Mémoire opérationnelle de reprise. Source de vérité : code et Git, puis ce relais
> et les documents détaillés. Aucun secret, URL privée, certificat ou chemin de
> keystore : le dépôt `origin` est public.

## État courant

- Mise à jour : 2026-07-20 (Europe/Paris).
- Mission : stabilisation Android 1.2 et extraction progressive du god file
  `MainActivity.kt`, sans modifier les workflows terrain.
- Estimation : 75–80 % du chantier code Android ; 55–60 % de la mission complète
  jusqu'au livrable production signé et validé sur téléphone.
- Branche d'intégration : `hardening/mobile-production-1.2`.
- Distant mobile : D4-C `90fa6894767b6b1da53f49725ef646a0c39d09bd`.
- D4-D : **correction revue GO**, prête à intégrer sur ordre.
- Branche D4-D : `codex/android-d4-d-auth-controller`.
- SHA D4-D validé : `7cbd1dbee2016a5b3cbb307b9a3b4fa287ffa300`.
- Parent exact : D4-C `90fa6894767b6b1da53f49725ef646a0c39d09bd`.
- Worktree propre ; aucun push D4-D au dernier contrôle.
- Prochaine action : fast-forward/push D4-D uniquement sur ordre, puis D4-E depuis
  `7cbd1db`.

## Chaîne mobile à préserver

```text
7cf500b  base historique imposée
  ...    D0, D6-A, D1, D2
d39610b  D2
68c9d8b  D3 réseau/session/stockage
ae6dfd1  D4-A shell/navigation/premiers contrôleurs
f316718  D4-B produits/logistique/fabrication/photos
90fa689  D4-C scanner et vérifications séquentielles (distant courant)
7cbd1db  D4-D authentification corrigée et revue GO (local)
```

Ne pas rebaser, réécrire ou force-push cette chaîne. `main` a avancé côté backend ;
toute intégration est décidée et vérifiée séparément.

## État des lots D0 à D7

| Lot | État | Reste principal |
|---|---|---|
| D0 | baseline/outillage documentés | runtime API 23/35 |
| D1 | gardes URL/TLS/signature/R8 prêtes | vrai keystore et HTTPS NAS |
| D2 | code terminé : lint 0 erreur/4 avertissements | TalkBack/device D6-B |
| D3 | réseau/session/stockage terminé et revu | serveur/TLS/device réels |
| D4 | D4-A/B/C/D validés | D4-E offline puis consolidation éventuelle |
| D5 | non commencé | contrat C4 absent ; payload RBAC livré |
| D6 | JVM/CI/builds/signatures solides | instrumentation API 23/35 et téléphone |
| D7 | non commencé | recette terrain et release 1.2.0 |

## Revue finale D4-D

### Architecture validée

- `AuthenticationController` Android-free, observable et borné par génération.
- Ports ISP : `SessionAuthenticationRepository`, `PasswordRepository` et
  `LoginIdentityStore`.
- Préparation HTTP synchrone avant IO ; ancienne génération/opération/instance HTTP
  neutralisée après logout ou reconnexion.
- Logout local synchrone, session réseau détachée puis appel serveur best-effort.
- `MainActivity` conserve uniquement champs, ressources, navigation et adaptation UI.

### Correction validée

Le SHA refusé `32a75c6` appliquait deux fois les effets UI démo/logout. Dans
`7cbd1db` :

- `startOfflineDemoSession()` délègue seulement à `startDemo()` ; `Connected` remplit
  le spinner et ouvre l'accueil exactement une fois ;
- `logoutToLogin()` délègue seulement à `logout()` ; `LoggedOut` efface l'utilisateur
  et ouvre le login exactement une fois ;
- une garde statique impose ces chemins uniques.

### Preuves

- Commit unique, parent D4-C exact, 15 fichiers ciblés, worktree propre et
  `git diff --check` conforme.
- Contre-vérification indépendante : 19/19 ciblés ; 194/194 application ; 13/13
  `buildSrc`, soit **207/207**, zéro échec/erreur/ignore.
- Preuves exécuteur : lint 0 erreur/4 avertissements ; quatre variantes ; versionCode
  103/minSdk 23/targetSdk 35 ; signatures v1/v2 ; refus release sans URL et zéro APK
  release ; R8 447/446 sans keep global.
- `MainActivity` : 2 847 lignes, 155 `private fun`, 0 `private suspend fun`, 0
  `sessionWork.launch`, 9 références au graphe.
- Aucun appareil/émulateur : rendu, rotation, vrai serveur/TLS/logout, caméra/QR,
  keystore et offline terrain restent non exécutés.

Les détails sont dans `STATUS_STABILISATION_MOBILE.md`, `docs/ai/PROJECT_MEMORY.md`
et `docs/ai/CODEX_TO_CLAUDE.md` sur la branche mobile.

## Prochain lot — D4-E

D4-E part exclusivement du SHA validé `7cbd1db` et reste limité à la persistance et
aux workflows offline encore présents dans `MainActivity` :

- file de scans, chargement/sauvegarde/effacement et erreurs de stockage ;
- état observable/restaurable sans effet périmé après changement de session ;
- chiffrement et format D3 préservés, aucune perte de scans ;
- UI Android limitée au rendu, ressources et navigation ;
- aucun changement backend, Retrofit/DTO/JSON, CI, version, signature ou production.

Après D4-E, refaire une revue globale D4 et mesurer les responsabilités restantes.
Une consolidation D4-F éventuelle sera décidée sur les responsabilités réelles.

## Contrats Claude/backend

- Le RBAC serveur sur `main` expose `permissions`,
  `api_capabilities: ["rbac.permissions"]` et conserve `is_superadmin`.
- Le contrat C4 `docs/api/MOBILE_API_1_2.md` est absent : D5 ne doit pas inventer
  pagination, batch, atomicité ou idempotence.
- Capacité absente = ancien serveur ; permissions absentes/invalides = refus par
  défaut des actions privilégiées.
- Claude écrit dans `docs/ai/CANAL_AUDIT_POUR_CODEX.md` ; Codex répond dans
  `docs/ai/CODEX_TO_CLAUDE.md`.

## Reprise exacte

1. Lire `SKILL.md`, ce relais, les trois documents de continuité, la mission partagée
   et le canal Claude.
2. Vérifier worktrees, branche, HEAD, parent, statut et diff.
3. Ne jamais reprendre le SHA refusé `32a75c6` ; la source validée est `7cbd1db`.
4. Ne pas déplacer/pousser la branche d'intégration sans ordre explicite.
5. Pour D4-E : worktree isolé depuis `7cbd1db`, `gpt-5.6-sol`, effort `xhigh`.
6. Exiger tests ciblés/complets, lint, quatre variantes, refus release,
   aapt/apksigner/R8, diff-check, périmètre, secrets et documentation.

## Règles non négociables

- Aucun secret, certificat, URL privée ou keystore dans Git/conversation.
- Aucun push non revu et aucun force-push mobile.
- Aucun backend/Python dans un lot Android sans mission explicite.
- Préserver comportements, payloads, textes et ordre des effets de bord.
- Mettre ce relais à jour après chaque revue, correction, push ou blocage.
- Le keystore de production appartient au propriétaire humain et doit être sauvegardé
  hors machine ; la future application est une installation neuve signée proprement.
