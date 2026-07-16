# MISSION C — Durcissement backend Python/FastAPI

> **Fiche autonome — v1 (cadrage coordinateur Fable 5, spec PO du 2026-07-16).**
> Branche future : `hardening/backend-post-rbac`, worktree dédié.
> **Point de départ : `main` APRÈS fusion de la mission A (Import/Export + Legacy)
> PUIS de la mission B (RBAC).** Position dans la file : **3e** — l'ordre est imposé
> par les dépendances (C5 audite le portail tel que mergé, C6 audite la Legacy DB
> construite en A, les guards touchés par C2/C4 seront ceux réécrits par B).
> La migration **0021 reste réservée au RBAC** ; le durcissement prend les numéros
> suivants (0022+ chaîne principale, et le prochain numéro de chaque chaîne
> mirror/portal/legacy si besoin).
> Référence : `SKILL.md` racine (priorité 1 = sécurité). Coordination : même
> protocole que les missions A/B (coordinateur Fable 5, exécuteurs par lot, un seul
> exécuteur à la fois, revue coordinateur entre lots, STATUS + push après revue).

## Objectif

Corriger les risques relevés à l'audit, auditer le portail client (absent du premier
audit), et fournir les contrats API fiables nécessaires à l'application mobile 1.2.
Le livrable du Lot C4 (contrat API mobile) sera consommé par une **future mission D
(Android 1.2, Lot D5)** — à cadrer séparément par le PO.

## Points d'ancrage vérifiés dans le code (2026-07-16, branche mission A v1.9.0)

- **C1 confirmé** : 3 générateurs de numéros métier en `COUNT(*)` →
  `delivery_note.py:30`, `manufacturing_sheet.py:28`, `bundle.py:20`
  (`app/domain/repositories/`). Réutilisation de numéro possible après suppression +
  course en concurrence.
- **C5** : le portail a subi une revue multi-agents (10 angles) avant merge PR #41
  (8 bugs corrigés dont un TOCTOU d'attribution produit prouvé par test de
  concurrence). Le Lot C5 **part de ces conclusions** (vérifier les 8 correctifs
  toujours en place, puis compléter les angles de la spec PO non couverts) — pas de
  re-audit à l'aveugle.
- **Déjà acquis par la mission A** (ne pas refaire) : `uv.lock` tracké (Lot 4A) ;
  lectures d'upload bornées `csv_max_bytes + 1` sur les imports catalogue/legacy ;
  `openpyxl` épinglé `>=3.1,<4`. Le Lot C2 étend ces bornes au reste des surfaces.
- **C3** : une demande CI liée à Trivy existe déjà (`docs/ai/DEMANDE_CI_FIX_TRIVY.md`,
  non tracké côté PO) — à intégrer au lot.
- Baseline chiffrée à re-établir au C0 (post-merges) ; à ce jour : 775 tests, ruff 0.

## Lots (spec PO, annotée coordination)

### Lot C0 — Baseline et audit différentiel — **Sonnet 5 · medium**
Rebaser sur `main` post-RBAC. Inventaire FastAPI, portail, bases
principale/mirror/portal/legacy. Vérifier migrations et versions déclarées.
Lancer Ruff, Bandit, pip-audit, compilation, suite pytest complète.
Créer `STATUS_DURCISSEMENT_BACKEND.md`. **Aucune correction dans ce lot.**
Critère : baseline reproductible + liste des écarts confirmés (chaque écart de la
présente fiche re-vérifié sur l'état réel post-merges).

### Lot C1 — Numéros métier transactionnels — **Opus 4.8 · high**
Cibles : BDL/bundles, bons de livraison, fiches de fabrication (les 3 points
d'ancrage ci-dessus). Compteur SQL monotone (table de compteurs ou équivalent) au
lieu de `COUNT(*)+1` ; verrouillage transactionnel (`SELECT … FOR UPDATE` ou
équivalent MariaDB) ; initialisation depuis le maximum existant ; jamais de
réutilisation d'un numéro supprimé ; collisions capturées + rollback géré ;
étudier le soft-delete pour les documents de traçabilité (recommandation motivée
au PO si changement de sémantique). Migration : **0022** (ou prochain dispo).
Tests obligatoires : suppression du dernier document puis re-création (le numéro ne
doit PAS être repris) ; 10-20 créations concurrentes sur MariaDB réel ; unicité +
ordre monotone + zéro 500 ; migration montante + scénario de restauration.

### Lot C2 — Limites des requêtes et uploads — **Opus 4.8 · high**
Limite globale configurable sur les corps HTTP (middleware) + 413 propre ;
contrôle `Content-Length` ET comptage réel du flux (chunked) ; lecture bornée
`max+1` généralisée ; limites spécifiques JSON / CSV-XLSX / images / PDF ;
bornes lignes-colonnes-taille de cellule Excel ; protection contre les XLSX
fortement compressés (zip-bomb : ratio/dézip borné) ; validation des signatures
réelles images/PDF (magic bytes, pas l'extension) ; volet ops : config du reverse
proxy NAS documentée. Tests : gros JSON anonyme sur `/api/mobile/login` (avant
auth !), multipart sur chaque route d'upload, chunked body, XLSX compressé,
fichiers corrompus.

### Lot C3 — Configuration de production et supply-chain — **Sonnet 5 · medium**
Validateur de configuration appelé automatiquement en prod : démarrage REFUSÉ si
HTTPS/cookies sécurisés/secrets/réseaux invalides (fail-closed, avec message
d'erreur actionnable — et mode dev inchangé). Corriger les exemples HTTP
contradictoires du README. `uv sync --frozen` obligatoire (CI + Docker),
`uv.lock` reste tracké. pytest mis à jour (avis en cours), audit des dépendances
dev incluses. GitHub Actions épinglées par SHA ; Trivy épinglé + checksum vérifié
(reprendre `DEMANDE_CI_FIX_TRIVY.md`) ; image Python épinglée par digest ; SBOM
généré pour les images de prod.
Critère : un conteneur volontairement mal configuré refuse de démarrer.

### Lot C4 — Contrats API mobile et performances — **Opus 4.8 · high**
Paginer `/api/mobile/products` (`items`, `total`, `limit`, `offset` ou curseur) en
**conservant la compatibilité APK 1.1.2** (réponse legacy par défaut, opt-in
paginé, ou champ additif — au choix motivé de l'exécuteur). Endpoints batch
atomiques : vérification de scans, affectation d'un lot, changement de statut,
opérations qualité/logistique adaptées — avec **clé d'idempotence**, réponse
détaillée par élément, sémantique tout-ou-rien vs succès partiel DÉFINIE et
documentée par endpoint. Éliminer les N+1 (bundles, champs personnalisés,
expéditions) ; indexer après `EXPLAIN` (migrations si besoin) ; borner/streamer
les exports mobiles volumineux.
Livrable : **contrat API documenté** (`docs/api/MOBILE_API_1_2.md`) consommé par le
futur Lot D5 Android. ⚠️ Zéro régression APK 1.1.2 (tests contrat existants verts
sans modification).
**Décisions FIGÉES avec Codex (canal `MISSION_PARTAGEE_MOBILE_1_2_CLAUDE_CODEX.md`,
2026-07-16) — l'exécuteur C4 les applique telles quelles** :
pagination = `next_cursor` opaque + `has_more` (`total` optionnel, page 50 bornée,
curseur invalidé par changement de filtre → 400 `cursor_invalid`) ; atomicité par
invariant métier (scans check partiel ; affectation lot / transition statut /
bundle-BL-expédition tout-ou-rien ; QC atomique par produit partiel entre produits ;
photos BL indépendantes idempotentes) ; format de réponse batch unique (statut
global + `results[]` par élément) ; `Idempotency-Key` UUID scope (user, endpoint),
rétention 7 jours, 409 `idempotency_payload_mismatch` / `idempotency_key_expired` ;
capacités `api_capabilities` dans login ET `/me` (`products.cursor_pagination`,
`batch.scan_check`, `batch.status_transition`, `idempotency.v1`,
`rbac.permissions`) distinctes des permissions RBAC ; tests contrat = rejeu,
conflit, expiration, atomicité prouvée en base, erreurs par élément, compat 1.1.2.

### Lot C5 — Audit complet du portail client — **Opus 4.8 · high**
Partir de la revue multi-agents PR #41 (vérifier les 8 correctifs, réutiliser les
tests de concurrence existants). Vérifier et TESTER : isolation stricte
`apsys_qr_portal` ; hashage/politique des mots de passe ; mot de passe temporaire à
usage unique + changement forcé ; rotation/invalidation de session ; cookies
Secure/HttpOnly/SameSite + préfixe `__Host-` ; CSRF lié à la session ; rate-limit
IP+compte+session ; refus génériques anti-énumération ; séparation parfaite entre
organisations (multi-tenant) ; concurrence des attributions de produits ;
révocation immédiate d'un droit ; absence de tokens QR dans les réponses portail ;
`no-store`/`noindex`/CSP/journalisation ; anti-lockout administrateurs ; fixation
de session et rejeu.
Critère : tests multi-tenant + tests concurrents réels sur MariaDB (pas de
vérification sur papier).

### Lot C6 — Legacy DB, imports et charge — **Sonnet 5 · medium**
Isolation `apsys_qr_legacy` vérifiée ; import/remplacement/suppression d'un jeu de
données testés ; bornes XLSX/CSV en taille décompressée ET nombre de lignes ;
pagination obligatoire de la consultation ; recherche des requêtes non indexées ;
test à plusieurs dizaines de milliers de lignes ; le bouton de signalement
n'autorise aucune injection de contexte ni fuite inter-base.

### Lot C7 — Qualité, couverture et observabilité — **Sonnet 5 · medium**
Séparation nette unitaires / intégration MariaDB / concurrence ; couverture en CI
(priorité : sécurité, transactions, portail, API mobile) ; Pyright ou mypy
progressif sur les nouvelles couches ; avertissements Starlette/httpx et Passlib
corrigés ; métriques latence/taille requêtes/erreurs 413-429-500 (s'appuyer sur le
mini-Sentry existant `error_logs`/`record_system_event`) ; tests de charge ciblés
(login, recherche, produits mobiles, imports) ; timeout explicite Testcontainers.

### Lot C8 — Recette et livraison — **Sonnet 5 · medium** (+ PR coordinateur)
Suite complète verte ; Ruff/Bandit/pip-audit/Gitleaks/Trivy verts ; test de
migration depuis une sauvegarde représentative ; rollback documenté ; recette
Docker NAS avec reverse proxy HTTPS ; vérification mobile 1.1.2 avant déploiement ;
doc d'exploitation + CHANGELOG ; revue coordinateur puis pull request.

## Definition of Done backend (PO)

- Aucun numéro métier réutilisable ou concurrent.
- Aucun corps HTTP chargé sans limite.
- Portail client audité et isolé.
- Configuration de production fail-closed.
- API mobile paginée et batchée.
- Aucun problème Bandit moyen/élevé.
- Aucune vulnérabilité runtime connue.
- Suite complète et migrations vertes.

## Garde-fous coordination

- **Ne démarre qu'après merge A puis B** (C0 refuse de commencer sinon — le rebase
  est son premier geste). Si un lot de C devient urgent avant (faille active), le
  PO arbitre un détachement ponctuel.
- Un lot = un exécuteur = une revue coordinateur avant le suivant ; STATUS tenu ;
  push après chaque revue. Briefs détaillés émis par le coordinateur au démarrage
  (après C0, pour cibler l'état réel post-merges).
- Compatibilité descendante OBLIGATOIRE pendant toute la mission : APK 1.1.2
  fonctionnel à chaque lot (C4 y veille explicitement), portail et intranet
  iso-fonctionnels sauf durcissement voulu.
- Migrations coordonnées : 0022+ principale ; chaînes mirror/portal/legacy chacune
  son prochain numéro ; toute migration non prévue = STOP PO.
- Versionnage : bump minor par lot fonctionnel (patch pour C0), CHANGELOG,
  pyproject + `__init__.py`.
