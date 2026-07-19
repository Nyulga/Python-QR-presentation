# Brouillon de description de PR — Mission C, durcissement backend

> Brouillon déposé par l'exécuteur du Lot C8 pour le coordinateur. La PR
> elle-même (titre, ouverture, base/tête) est créée par le coordinateur après
> revue de ce lot — ce fichier n'est qu'un point de départ à ajuster.

**Base** : `main` (`00a6bf8`, v1.18.0, post-missions A+B)
**Tête** : `hardening/backend-post-rbac` (v1.23.1)

## Objectif

Durcissement backend post-RBAC : numéros métier transactionnels, bornes de
requêtes/uploads, configuration de production fail-closed, contrat API
mobile 1.2 (pagination + batchs + idempotence), audit complet du portail
client et de la base Legacy, qualité/couverture/observabilité, et recette
finale. Aucune fonctionnalité nouvelle côté utilisateur — durcissement et
audit à iso-comportement, sauf améliorations de sécurité explicitement
voulues (documentées lot par lot ci-dessous).

## Lots (C0 → C8)

| Lot | Contenu | Version |
|---|---|---|
| C0 | Baseline et audit différentiel (aucune correction) | 1.18.1 |
| C1 | Numéros métier transactionnels (compteur verrouillé, fin des `COUNT(*)+1`) | 1.19.0 |
| C2 | Limites des requêtes et uploads (plafond corps HTTP, bornes upload) | 1.20.0 / 1.20.1 |
| C3 | Configuration de production fail-closed + supply-chain CI | 1.21.0 |
| C4 | Contrat API mobile 1.2 (pagination curseur, batchs, idempotence) | 1.22.0 |
| C5 | Audit complet du portail client (10 surfaces, conformité intégrale) | 1.22.1 |
| C6 | Audit complet Legacy DB (8 surfaces, conformité intégrale) | 1.22.2 |
| C7 | Qualité, couverture et observabilité | 1.23.0 |
| C8 | Recette et livraison (ce lot) | 1.23.1 |

## Migrations

- **`0022_document_counters`** (chaîne principale) : table `document_counters`
  (une ligne par type de document — BL/fiche de fabrication/bundle),
  seedée au **MAX du suffixe numérique des serials existants + 1** (jamais
  `COUNT+1` : un document supprimé ne doit jamais faire réattribuer son
  numéro). Réversible (`downgrade` = drop de la table, documents intacts).
- **`0023_idempotency_keys`** (chaîne principale) : table `idempotency_keys`
  (clé `(scope_user_id, endpoint, idempotency_key)`, expiration `TTL`
  configurable) pour le rejeu sûr des endpoints batch mobiles. Réversible.
- **Aucune migration** sur les chaînes mirror/portal/legacy pendant toute la
  mission C0→C8.
- **Test de recette dédié** (Lot C8) : upgrade depuis un état pré-mission
  (`0021`) peuplé de données représentatives GÉNÉRÉES (111 lignes, trous de
  numérotation volontaires) → `head` → `downgrade` complet → données métier
  intactes, compteurs vérifiés collision-free. Détail :
  `docs/ai/STATUS_DURCISSEMENT_BACKEND.md` §13.2.

## Impacts déploiement

- **Aucune action manuelle requise** pour les migrations 0022/0023 (seed
  automatique et déterministe).
- **⚠️ Rappel piège connu** (déjà vrai avant cette mission, RE-confirmé) :
  `docker compose build` doit reconstruire **toutes** les images AVANT
  `migrate upgrade` — une dépendance/un modèle Python non repris par une
  image non reconstruite fait échouer la migration ou, pire, la valide
  silencieusement en retard.
- **Nouvelles variables optionnelles** (toutes avec un défaut sûr —
  `.env` inchangé = comportement identique à avant la mission) :
  `APSYS_MOBILE_PRODUCTS_PAGE_SIZE` (défaut 50), `APSYS_IDEMPOTENCY_RETENTION_DAYS`
  (défaut 7), `APSYS_PORTAL_ASSET_VIEW_SESSION_ATTEMPTS`/`_WINDOW_SECONDS`
  (défauts 60/600), `APSYS_MAX_REQUEST_BODY_BYTES`/`APSYS_PUBLIC_MAX_REQUEST_BODY_BYTES`
  (défauts 100 Mo/1 Mo). Détail : `docs/PROD_CHECKLIST.md` §4bis.
- **Validateur de configuration fail-closed** (C3) : en production, les 2
  applications refusent de démarrer si la config est dangereuse (secret
  faible, HTTP en public, cookies non sécurisés, bases partageant des
  identifiants...). **Vérifier tous les secrets `.env` AVANT déploiement** —
  sinon le conteneur ne devient jamais `healthy` (les logs indiquent la
  variable en cause, jamais sa valeur).
- **Rollback documenté** : `docs/PROD_CHECKLIST.md` §15bis (ordre exact
  downgrade Alembic → retour d'image Docker → restauration depuis backup si
  nécessaire).
- **Reverse proxy DSM** : plafonds de corps HTTP à aligner
  (`client_max_body_size 100m` intranet / `1m` public) — détail §10.1,
  inchangé par rapport à sa dernière relecture (toujours exact).

## Compatibilité descendante

- **API mobile 1.1.2 (APK actuel) : ZÉRO régression.** Les 8 fichiers de
  test contrat (`test_api_auth.py`, `test_api_mobile_split.py`,
  `test_api_product.py`, `test_mobile_logistique.py`,
  `test_mobile_logistique_specific.py`, `test_mobile_references_contract.py`,
  `test_mobile_resolve_token.py`, `test_mobile_workflows.py`) ont un
  `git diff 00a6bf8..HEAD` **vide** sur toute la branche — vérifié au Lot
  C8, rejoués verts (55/55).
- Le contrat 1.2 (`docs/api/MOBILE_API_1_2.md`) est **additif uniquement** :
  pagination et batchs sont opt-in (absence de paramètre = réponse legacy
  identique à avant), consommés par la future mission mobile (Codex, D5).
- Portail et intranet : iso-fonctionnels, sauf durcissement volontaire
  documenté (rate-limit fiche portail C7, ex.).

## Preuves (détail complet dans STATUS)

- **Suite complète AVEC Docker** : voir `docs/ai/STATUS_DURCISSEMENT_BACKEND.md`
  §13.5 pour les chiffres finaux de ce lot (0 failed / 0 skipped exigé).
- **Outils** : `ruff`, `bandit -ll`, `mypy --strict` (nouvelles couches),
  `pip-audit` — tous propres (détail §13.4).
- **CI/Security** : verts sur le dernier push de la branche (constaté, pas
  relancé — `gh run list`).
- **Audits C5 (portail) et C6 (Legacy)** : conformité intégrale, aucun écart
  de production trouvé sur les 18 surfaces combinées.
- **DoD backend (PO)** : les 8 critères → preuve, tableau complet §13.1.

## Dettes assumées et backlog (transparence, pas des oublis)

- Couverture API mobile mesurée à 72 % (`serial.py`/`settings.py`/`users.py`
  peu exercés) — aucun gate posé, seuil à décider par le PO.
- FULLTEXT Legacy non posé (changement de schéma hors mandat), seuil de
  déclenchement consigné.
- `pytest -m unit` (suite rapide sans Docker) ne tient pas le <2 min visé :
  24-27 min réel, coût Argon2id délibéré sur les tests d'authentification
  (choix de sécurité assumé).
- Backlog missions futures : seuil de couverture CI, FULLTEXT Legacy si
  besoin réel, couverture API mobile ciblée, Mission E (Legacy→portail,
  cadrage fait), Mission D mobile Android (Codex).

## Revue demandée

- [ ] Relire le tableau DoD → preuve (§13.1 STATUS).
- [ ] Rejouer la suite complète AVEC Docker si souhaité (ou faire confiance
      aux chiffres consignés + CI verte).
- [ ] Valider le rollback documenté (§15bis PROD_CHECKLIST) — RAS attendu,
      jamais exécuté en conditions réelles.
- [ ] Arbitrer le backlog (seuil de couverture notamment).
- [ ] Ouvrir la PR vers `main` si tout est conforme.
