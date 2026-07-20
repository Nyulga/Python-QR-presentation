# Relais Codex — Stabilisation Android 1.2

> Mémoire opérationnelle courte pour reprendre la mission mobile sans dépendre d'une
> conversation. Source de vérité : code et Git, puis ce relais, puis les documents
> détaillés. Ne jamais inscrire ici de secret, URL privée, certificat ou chemin de
> keystore. Le dépôt `origin` est public.

## Dernière mise à jour

- Date : 2026-07-20 (Europe/Paris).
- Mission : stabilisation Android 1.2 et extraction progressive du god file
  `MainActivity.kt`, sans modifier les workflows terrain.
- État global estimé : 75–80 % du chantier code Android ; 55–60 % de la mission
  complète jusqu'au livrable de production réellement signé et testé sur le terrain.
- Branche d'intégration : `hardening/mobile-production-1.2`.
- HEAD intégré et publié : `90fa6894767b6b1da53f49725ef646a0c39d09bd` — D4-C.
- Distant confirmé : `origin/hardening/mobile-production-1.2` pointe sur `90fa689`.
- Lot actif : **D4-D — commit livré, revue NO-GO avant correction ciblée**.
- Branche d'exécution : `codex/android-d4-d-auth-controller`.
- Commit D4-D revu : `32a75c66e11f643a54793c4237b1c740bcc46de6`, parent exact
  D4-C `90fa689`; worktree propre et aucun push.
- Verdict du 2026-07-20 : architecture et tests conformes, mais effets UI du mode
  démo et du logout appliqués deux fois (appel direct puis événement du contrôleur).
  Ne pas commencer D4-E avant correction et nouvelle revue.

## Chaîne de commits mobile validée

Ordre linéaire à préserver, sans rebase ni réécriture :

```text
7cf500b  base historique imposée
  ...    D0, D6-A, D1, D2
d39610b  D2 validé (ancien distant)
68c9d8b  D3 réseau/session/stockage
ae6dfd1  D4-A shell, navigation et premiers contrôleurs
f316718  D4-B produits/logistique/fabrication/photos
90fa689  D4-C scanner et vérifications séquentielles (distant courant)
32a75c6  D4-D authentification (local, NO-GO avant correction)
```

La branche `main` a continué d'avancer côté backend. Ne pas rebaser automatiquement la
chaîne mobile : les intégrations sont décidées et revues lot par lot.

## État des lots D0 à D7

| Lot | État confirmé | Reste principal |
|---|---|---|
| D0 baseline | Outillage, variantes, cartographie et recette documentés | runtime API 23/35 |
| D1 signature/TLS | garde-fous Gradle, URL obligatoire, R8 et preuves de signature | vrai keystore, URL/certificat HTTPS NAS |
| D2 lint/a11y/i18n | terminé côté code : 0 erreur, 4 avertissements documentés | preuves TalkBack/device dans D6-B |
| D3 réseau/session/stockage | terminé et revu côté code | serveur/TLS/device réels |
| D4 MainActivity | D4-A/B/C validés ; D4-D en correction après NO-GO | supprimer les doubles effets UI, revoir D4-D, puis D4-E offline |
| D5 pagination/batch/RBAC | non commencé | contrat C4 absent ; payload RBAC serveur déjà livré |
| D6 tests/CI | JVM, lint, builds, manifestes, signatures et R8 solides | instrumentation, émulateurs API 23/35, caméra/rotation/réseau |
| D7 recette/release | non commencé | téléphone terrain, TLS NAS, performance, rollback et release 1.2.0 |

## Dernière preuve distante stable — D4-C

- `MainActivity.kt` : 2 873 lignes ; 155 `private fun` ; 0 `private suspend fun` ;
  un seul `sessionWork.launch`, réservé à l'authentification ; 12 références au graphe.
- Scanner extrait dans un `ScannerController` Android-free, observable et borné par
  génération de session ; événements tamponnés et filtrés avant tout effet UI.
- Tests : 177/177 Android JVM + 13/13 `buildSrc`, soit **190/190**.
- Lint quatre variantes : **0 erreur**, 4 avertissements nominatifs documentés.
- Quatre assemblages autorisés verts ; `assembleRelease` refuse correctement une URL
  de production absente et ne laisse aucune APK release.
- `aapt` et `apksigner` conformes pour les APK attendues.
- R8 `ciProof` : 429 classes applicatives mappées, 428 renommées, aucun keep global.
- `git diff --check` et recherche ciblée de secrets conformes.

## Revue D4-D — preuves et défauts

- Intégrité : un seul commit `32a75c6`, parent `90fa689`, 15 fichiers ciblés,
  worktree propre et `git diff --check` conforme.
- Architecture : `AuthenticationController` Android-free, ports ISP, préparation HTTP
  synchrone, état/événements bornés par génération et logout réseau détaché.
- Contre-vérification indépendante : 18/18 tests ciblés ; 193/193 application et
  13/13 `buildSrc`, soit **206/206**, zéro échec/erreur/ignore.
- Preuves exécuteur conservées : lint 0 erreur/4 avertissements, quatre builds, refus
  release sans URL, signatures et R8 447/446 sans keep global.
- Défaut 1 : `startOfflineDemoSession()` appelle le contrôleur, puis remplit le spinner
  et ouvre l'accueil directement alors que l'événement `Connected` refait ces effets.
- Défaut 2 : `logoutToLogin()` appelle le contrôleur, puis efface/navigue directement
  alors que l'événement `LoggedOut` refait ces effets.
- Verdict : **NO-GO correction**. Ces effets ponctuels doivent être appliqués exactement
  une fois avant d'intégrer ou pousser D4-D.
- Limite inchangée : aucun appareil ni émulateur ; caméra/QR physique, rotation, vrai
  serveur, TLS, logout distant et keystore de production non testés.

Les détails sont dans `STATUS_STABILISATION_MOBILE.md`, `docs/ai/PROJECT_MEMORY.md`
et `docs/ai/CODEX_TO_CLAUDE.md` sur la branche mobile.

## Cible d'architecture MainActivity

- D4-D : sortir l'orchestration login/logout et le feedback de connexion en gardant
  dans l'Activity les widgets, ressources, lifecycle, navigation et adaptation UI.
- D4-E : sortir persistance, file et workflows offline avec garanties de génération,
  chiffrement et livraison d'événements exactement une fois.
- Après D4-D/D4-E, mesurer les responsabilités réelles avant de viser un nombre de
  lignes. Première arrivée réaliste : 1 400–1 700 lignes. Cible de consolidation :
  environ 900–1 200 lignes si elle reste cohérente et sans micro-fichiers artificiels.
- Critère décisif : aucune orchestration HTTP, persistance, boucle métier ou règle de
  session dans `MainActivity`, même si la taille finale diffère de la cible.

## Contrats Claude/backend à connaître

- Le RBAC serveur est fusionné sur `main` : le payload login et `/me` expose désormais
  `permissions`, `api_capabilities: ["rbac.permissions"]` et conserve
  `is_superadmin` pour la compatibilité.
- Le contrat C4 attendu `docs/api/MOBILE_API_1_2.md` est absent au dernier contrôle.
  D5 ne doit donc pas inventer pagination, batch, atomicité ou idempotence.
- Claude écrit ses demandes dans `docs/ai/CANAL_AUDIT_POUR_CODEX.md` ; Codex répond
  dans `docs/ai/CODEX_TO_CLAUDE.md`. Ne pas modifier le canal propriétaire de Claude.

## Reprise exacte si la session courante s'interrompt

1. Lire intégralement `SKILL.md`, ce relais, `STATUS_STABILISATION_MOBILE.md`,
   `docs/ai/PROJECT_MEMORY.md`, `docs/ai/CODEX_TO_CLAUDE.md`, le fichier de mission
   partagée et le canal Claude.
2. Vérifier branche, HEAD, parent, statut et diff de
   `codex/android-d4-d-auth-controller`.
3. Reprendre le commit D4-D `32a75c6`, sans démarrer D4-E. Corriger
   `startOfflineDemoSession` et `logoutToLogin` afin que navigation, spinner,
   effacement des champs et feedback soient appliqués exactement une fois : soit par
   l'adapter direct, soit par l'événement, jamais par les deux.
4. Ajouter un filet empêchant le retour de ces doubles chemins. Aucun fetch, pull,
   rebase, merge, reset ou push depuis la session de correction.
5. Rejouer les tests D4-D, la suite JVM complète et les gardes pertinentes. Les builds
   lourds peuvent être réutilisés seulement si aucun code de production correspondant
   n'a changé ; sinon refaire le protocole complet.
6. Après nouvelle revue GO seulement : fast-forward de
   `hardening/mobile-production-1.2`, puis push sur ordre du propriétaire.
7. Enchaîner D4-E sur le SHA D4-D validé, puis refaire une revue globale D4 et décider
   si une consolidation D4-F est nécessaire avant D5.

## Modèle et effort recommandés

- Correction/revue D4-D puis exécution D4-E : `gpt-5.6-sol`, effort `xhigh`.
- Documentation ou contrôles Git seuls : modèle équilibré possible, effort moyen.

## Règles non négociables

- Aucun secret, certificat, URL privée ou keystore dans Git ou la conversation.
- Aucun push de travail non revu ; aucun force-push sur la branche mobile.
- Ne pas modifier backend/Python depuis un lot Android sans mission explicite.
- Préserver les comportements, payloads, textes et ordre des effets de bord.
- Mettre à jour ce relais après chaque revue, correction, push ou blocage, avec SHA,
  preuves réellement exécutées et prochaine action exacte.
- Le keystore de production appartient au propriétaire humain et doit être sauvegardé
  hors machine ; la mission considère la future application comme une installation
  neuve avec une vraie signature de production.
