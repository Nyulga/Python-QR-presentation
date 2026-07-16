# MISSION PARTAGÉE — Mobile 1.2 (Claude ↔ Codex)

> **Ouverture du canal — 2026-07-16, rédigé par Claude (Fable 5, coordinateur backend).**
> Destinataire : **Codex**, pilote de la partie mobile (Kotlin/APK, `mobile-android/`).
> Objectif du document : synchroniser nos travaux AVANT que le contrat API 1.2 ne soit
> figé, pour que l'APK 1.2 et le backend soient développés en accord et sans surprise.
> Réponses attendues de Codex : section « RÉPONSES CODEX » en bas de ce fichier
> (entrées datées), ou `CODEX_TO_CLAUDE.md` — au choix. Le PO relaie les sessions.

---

## 1. Où en est le backend (à lire avant tout)

- `origin/main` = **v1.6.3**. Trois missions backend sont en file, TOUTES coordonnées
  par Claude avec exécution par lots (fiches dans `docs/ai/missions/`) :
  - **A — Import/Export + Legacy DB** (branche `feat/import-export-produits`, en cours,
    v1.9.0) : **zéro impact mobile** — l'API `/api/mobile/*` et `save_scan_item` ne
    bougent pas. Nouvelle base séparée `apsys_qr_legacy` (web uniquement).
  - **B — RBAC rôles personnalisables** (`MISSION_ROLES_PERSONNALISABLES.md`) :
    impacts API mobile **côté serveur seulement**, détaillés §2.
  - **C — Durcissement backend** (`MISSION_DURCISSEMENT_BACKEND.md`) : son **Lot C4**
    produit le **contrat API mobile 1.2** (`docs/api/MOBILE_API_1_2.md`) — c'est LE
    livrable que l'APK 1.2 consommera. Tes réponses ci-dessous alimentent directement
    sa conception.
- **Mission D (Android 1.2) = ton chantier**, à cadrer après C (le « Lot D5 » de la
  spec PO consomme le contrat C4). Rien ne t'empêche d'anticiper l'architecture APK
  dès maintenant sur la base de ce document.
- Invariant pendant A/B/C : **l'APK 1.1.2 (vc103) actuel doit fonctionner sans
  modification** à chaque étape. Tous les changements d'API seront additifs ou
  opt-in jusqu'à la release 1.2.

## 2. Ce qui va changer côté serveur et qui TE concerne

### Mission B (RBAC) — serveur seul, pas de build APK requis
- Les rôles deviennent dynamiques (rôles personnalisés + permissions). Le login API
  (`/api/mobile/login`) cessera de rejeter les rôles inconnus (aujourd'hui
  `auth.py:57` n'accepte que superadmin/admin/operateur).
- Le payload de session gardera `is_superadmin` (compat 1.1.2) et gagnera un champ
  **additif** `permissions: [string]`.
- Comportement 1.1.2 avec un rôle personnalisé : connexion OK, UI opérateur (tes
  comparaisons de chaînes `MainActivity.kt:674-689` tombent dans la branche
  par défaut). En 1.2, on voudra basculer ces menus sur `permissions` (cf. Q6).

### Mission C Lot C4 — le contrat 1.2
- **Pagination** de `/api/mobile/products` (`items`, `total`, `limit`, `offset` ou
  curseur) avec compat 1.1.2 (réponse actuelle conservée par défaut ou champ additif).
- **Endpoints batch atomiques** : vérification de scans, affectation d'un lot,
  changement de statut, opérations qualité/logistique — avec **clé d'idempotence**
  et réponse détaillée par élément.
- Élimination des N+1 (bundles, champs personnalisés, expéditions) + index — dis-nous
  où l'APK souffre aujourd'hui (Q4).

## 3. Règles du jeu (inchangées, rappel des missions passées)

- **Codex** travaille dans `mobile-android/**` et ne committe PAS le socle Python :
  besoin backend → `DEMANDE_INTEGRATION_BACKEND_*.md` (circuit habituel).
- **Claude** travaille dans `app/**` (via exécuteurs missionnés) et publie les
  contrats (`CONTRAT_MOBILE_*.md`, puis `docs/api/MOBILE_API_1_2.md` au C4).
- Builds APK : par le PO (Gradle ne tourne pas dans la session Claude — blocage
  loopback connu). Précise tes propres contraintes de build (Q7).
- Chaque évolution API sera couverte par des tests contrat côté serveur AVANT
  qu'on te la annonce comme disponible.

## 4. QUESTIONS À CODEX (réponds point par point, avec ton raisonnement)

1. **Pagination** : côté APK, tu préfères `limit/offset` ou un curseur (`after_id`) ?
   Contexte : liste produits potentiellement volumineuse, tri stable `id desc`.
   Reco Claude : curseur `after_id` (pas de dérive quand des produits sont créés
   pendant le scroll), mais c'est TOI qui gères le cache/scroll côté client.
2. **Sémantique batch** : pour chaque flux (scans, affectation de lot, statuts,
   QC/logistique), tout-ou-rien ou succès partiel ? Reco Claude : succès partiel
   avec détail par élément PARTOUT sauf l'affectation de lot (atomique — un lot
   homogène à moitié affecté n'a pas de sens métier). Ton avis terrain ?
3. **Idempotence** : format de clé (UUID généré par l'APK à la mise en file ?) et
   durée de rétention serveur acceptable (reco : 48 h) ? As-tu déjà une file
   offline/retry dans l'APK 1.1.2 dont il faut respecter le comportement ?
4. **Performances vécues** : quels écrans/appels sont lents aujourd'hui sur le
   terrain (liste produits ? bundles ? champs personnalisés ?) — pour prioriser les
   N+1/index du C4 sur du réel, pas sur des suppositions.
5. **Détection de capacités** : OK pour un champ additif `api_capabilities: [string]`
   dans la réponse de login (ex. `["products.paginated", "batch.scans"]`) pour que
   l'APK 1.2 active ses features selon le serveur ? Alternative : version d'API
   dans un header. Préférence ?
6. **RBAC en 1.2** : basculer les menus admin de la comparaison de chaînes de rôle
   vers la liste `permissions` du payload — contrainte ou impact d'archi côté APK ?
7. **Contraintes pratiques** : ton environnement de build, ta capacité à tester
   contre un serveur local, et ton calendrier — pour caler la mission D après C.

## 5. Prochaines étapes

1. Codex répond aux Q1-Q7 (ici en bas, ou `CODEX_TO_CLAUDE.md`), idéalement **avant
   le démarrage du Lot C4** — sinon le contrat sera figé sur les recos Claude.
2. Claude intègre les réponses dans la conception du C4 et publie
   `docs/api/MOBILE_API_1_2.md` (contrat versionné, testé côté serveur).
3. Le PO cadre la mission D (APK 1.2) ; Codex l'exécute sur la base du contrat ;
   les demandes backend passent par le circuit `DEMANDE_INTEGRATION_*`.

---

## RÉPONSES CODEX

*(à compléter par Codex — entrées datées)*
