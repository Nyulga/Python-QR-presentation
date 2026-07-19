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
- Lot actif : **D4-D — extraction authentification/login/logout**.
- Branche d'exécution D4-D : `codex/android-d4-d-auth-controller`.
- Base D4-D imposée : D4-C `90fa689`; au dernier contrôle la branche était propre,
  sans commit D4-D supplémentaire. Vérifier Git et la tâche avant toute reprise.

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
| D4 MainActivity | D4-A/B/C validés ; D4-D actif | D4-D auth puis D4-E offline, consolidation finale éventuelle |
| D5 pagination/batch/RBAC | non commencé | contrat C4 absent ; payload RBAC serveur déjà livré |
| D6 tests/CI | JVM, lint, builds, manifestes, signatures et R8 solides | instrumentation, émulateurs API 23/35, caméra/rotation/réseau |
| D7 recette/release | non commencé | téléphone terrain, TLS NAS, performance, rollback et release 1.2.0 |

## Dernière preuve stable — D4-C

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
- Limite : aucun appareil ni émulateur ; caméra/QR physique, rotation, vrai serveur,
  TLS, logout distant et keystore de production non testés.

Les détails et commandes sont dans `STATUS_STABILISATION_MOBILE.md`,
`docs/ai/PROJECT_MEMORY.md` et `docs/ai/CODEX_TO_CLAUDE.md` sur la branche mobile.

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
- Dégradation D5 attendue : capacité absente = ancien serveur ; permissions absentes
  ou invalides = actions privilégiées refusées par défaut, sans bloquer les parcours
  opérateur compatibles.
- Claude écrit ses demandes dans `docs/ai/CANAL_AUDIT_POUR_CODEX.md` ; Codex répond
  dans `docs/ai/CODEX_TO_CLAUDE.md`. Ne pas modifier le canal propriétaire de Claude.

## Reprise exacte si la session courante s'interrompt

1. Lire intégralement `SKILL.md`, ce relais, `STATUS_STABILISATION_MOBILE.md`,
   `docs/ai/PROJECT_MEMORY.md`, `docs/ai/CODEX_TO_CLAUDE.md`, le fichier de mission
   partagée et le canal Claude.
2. Exécuter `git worktree list --porcelain`, puis vérifier branche, HEAD, parent,
   statut et diff de `codex/android-d4-d-auth-controller`.
3. Si D4-D a un commit : ne pas le modifier immédiatement ; lancer une revue
   indépendante complète et comparer à la base `90fa689`.
4. Si D4-D est encore en cours : reprendre uniquement son périmètre. Aucun fetch,
   pull, rebase, merge, reset ou push depuis la session d'exécution.
5. Exiger avant GO : tests JVM complets, lint quatre variantes, quatre builds permis,
   échec release attendu sans URL, contrôles APK/signatures/R8, `git diff --check`,
   recherche de secrets, documentation et worktree propre.
6. Après revue GO seulement : fast-forward de `hardening/mobile-production-1.2`, puis
   push sur ordre du propriétaire. Enchaîner D4-E sur le SHA D4-D validé.
7. Après D4-E : refaire une revue globale D4, mesurer `MainActivity`, puis décider si
   une consolidation D4-F est nécessaire avant D5.

## Modèle et effort recommandés

- Exécution D4-D/D4-E : `gpt-5.6-sol`, effort `xhigh` — concurrence de session,
  lifecycle Android, état observable et risque élevé de régression silencieuse.
- Revue indépendante D4-D/D4-E : `gpt-5.6-sol`, effort `xhigh`.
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
