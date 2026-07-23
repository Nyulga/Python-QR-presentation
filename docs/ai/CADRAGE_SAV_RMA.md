# CADRAGE — Mission SAV / RMA (v1) — état des lieux avant implémentation

Rédigé par la coordination backend le 2026-07-23 (5 explorations parallèles du code, main
`038a42d` = v1.27.4). AUCUNE implémentation avant validation des décisions §8 par le PO.

## 1. État des lieux — un embryon de SAV existe déjà (à ne pas ignorer)

| Existant | Où | État |
|---|---|---|
| Statut produit `"SAV"` | `app/domain/constants.py:22` (`SAV_STATUS`), présent dans `ADMIN_STATUSES` et `OPERATOR_STATUSES` | actif ; statuts de sortie `"Réparé"`, `"Réformé"` existent aussi |
| Transition `Expédié → SAV` | API mobile batch, cible `return_sav` (`app/application/mobile_batch/__init__.py:121-125, 210-225`) + `secondary_actions` au scan (`product_import_service.py:250-255`) | seul garde-fou de transition SAV du projet ; motif journalisé, PAS de dossier |
| Formulaire SAV public | `app/web/routes/sav.py` (`GET/POST /sav`, honeypot+rate-limit+CSRF) → table `demandes_sav` (`models.py:527-544`, statuts nouvelle/en_cours/terminee/annulee) | **écriture seule** : `SavRepository.create()` sans list/find/update — AUCUNE UI interne ne lit ces demandes |
| Contact SAV par client | `Client.email_sav` (`models.py:562`), `resolve_for_client` | actif |

Il n'existe : aucun numéro RMA, aucune machine à états (nulle part dans le projet), aucune
permission `rma.*`/`sav.*`, aucune pièce jointe SAV, aucune consultation client.

## 2. Composants réutilisables (vérifiés fichier par fichier)

- **Numérotation concurrente** : `DocumentCounterRepository.reserve_next_serial`
  (`document_counter.py:65`) — verrou `SELECT...FOR UPDATE`, prouvé par
  `test_concurrent_reservations_are_unique_and_monotonic` (15 threads, MariaDB). Format actuel
  `PREFIXE000001` sans tiret, PAS de reset annuel → extension additive : clé annualisée
  (`rma_2026`, `rma_2027`…) + formatage `RMA-AAAA-XXXXXX` en couche domaine RMA.
- **RBAC** : famille `rma.*` = 1 bloc dans `PERMISSIONS_BY_DOMAIN` (`permissions.py:48`) +
  seed migration (patron `0021`) + guards `require_web_user`/`require_api_user`(+`user_can()`
  templates). L'UI d'admin des rôles affiche le nouveau domaine automatiquement.
- **Pièces jointes** : patron `DeliveryNotePhoto` (`models.py:756-783`) — **LONGBLOB en base**
  (conteneur read-only : AUCUN fichier disque dans ce projet, backup couvert d'office),
  vérification magic bytes (`file_signatures.py` images + check `%PDF-` de
  `quality_rules.py:396`), lecture bornée, permission avant download. Limites actuelles en dur
  → à rendre configurables (settings `APSYS_`) comme la mission l'exige.
- **Jetons publics** : `generate_public_token`/`is_valid_public_token`/`build_public_token_url`
  (`services/public_token.py`) — ~80 bits, format validé. ⚠️ AUCUNE révocation aujourd'hui →
  à ajouter pour le RMA (exigence §16-17 mission).
- **Étiquette + QR + PDF** : reportlab partout ; gabarit à calquer = **J8165**
  (`bundle_label_pdf`, `labels/documents.py:342` : 2×4 cellules 99×67 mm, QR 42 mm) — PAS le
  L6008 (planche 189 mini-étiquettes figée innled). `draw_qr` réutilisé tel quel. Route PDF =
  patron `logistique.py:564` (permission puis `Response(...pdf...)`).
- **Historique** : `ProductLogger` (`logger.py:30`, scrub + troncature, déjà utilisé par
  `/sav`) pour les événements liés à un serial ; pour le dossier multi-produits → table
  dédiée `rma_events` (patron append-only de `portal_audit_logs`/`controles_qualite_historique`).
- **Liste paginée + filtres** : patron `admin_bugs` (`web/routes/logs.py:36-98`) + repo
  `count()`/`list_recent(limit, offset, sort, **filters)`.
- **Mobile** : routeur additif `mobile_batch.py` (contrat 1.2 : `Idempotency-Key`,
  `error_code`, capacités de session `MOBILE_API_CAPABILITIES`), `resolve-token` pour le scan
  d'un QR. ⚠️ Aucun endpoint multipart mobile aujourd'hui (photos BL passent par une route
  web) → endpoints upload photo RMA à créer sur le patron BL.
- **Transactions** : `transaction(db)` (`core/uow.py:17`) — zéro commit en présentation
  (règle projet, allowlist vide).

## 3. Écarts mission ↔ existant (le « delta » à construire)

1. Tables `rma_cases`, `rma_items`, `rma_events`, `rma_comments`, `rma_attachments`
   (chaîne Alembic PRINCIPALE, prochaine révision `0024_*`) — tout est nouveau.
2. **Machine à états** : première du projet — module domaine pur (dict de transitions
   autorisées + cas d'usage transition unique), format mission §8 respecté.
3. Numéro `RMA-AAAA-XXXXXX` : tiret + année + reset annuel = extension du compteur (additive).
4. Statuts RMA en anglais technique + libellés FR : nouveau (les statuts produit sont des
   chaînes FR libres) — constantes RMA à part, aucune interférence avec les statuts produit.
5. Révocation/régénération du token public RMA : mécanisme neuf (simple : nouvelle valeur +
   audit ; l'ancienne 404).
6. Recalcul du statut produit à la clôture (avec restauration du statut antérieur) →
   `rma_items.previous_product_status` stocké à l'ajout ; règle « encore un autre RMA actif →
   reste SAV » = requête d'existence.
7. Consultation client : contrainte structurelle — l'app publique ne lit QUE la base miroir,
   le portail QUE la base portail+miroir. Toute consultation client passe par une PROJECTION
   (patron bons de livraison : principale → miroir → lecture scopée). Cf. décision D3.
8. Settings upload configurables (`APSYS_RMA_MAX_ATTACHMENT_BYTES`, types, quota/dossier).

## 4. Plan de développement proposé (lots, 1 branche + 1 exécuteur par lot)

| Lot | Contenu | Dépend de |
|---|---|---|
| **S1** | Domaine + stockage : entités, machine à états pure, compteur annualisé, migration `0024` (5 tables + index + FK), permissions `rma.*` + seed, tests domaine/migration | décisions §8 |
| **S2** | Cas d'usage + API interne : création/édition, items (doublon série refusé), transitions, affectation, clôture (résolution obligatoire), réouverture, commentaires (interne/client, suppression logique), pièces jointes (magic bytes, quotas), historique ; intégration statut produit (EN_SAV/recalcul) | S1 |
| **S3** | Web interne : liste paginée+filtres, création, détail à sections, actions gardées par permission | S2 |
| **S4** | Étiquette RMA : token public + révocation, `rma_label_pdf` (patron J8165), route PDF, événement d'historique | S2 |
| **S5** | Consultation client (selon D3) : projection miroir + page `/r/{token}` sur l'app publique, filtrage strict des champs/commentaires client | S4 |
| **S6** | Contrat serveur mobile : scan → créer/ajouter à un RMA, réception (état esthétique, accessoires), upload photos multipart, capacités de session — puis volet Kotlin par le DUO MOBILE (hors périmètre backend) | S2 (+S4 pour scan étiquette) |
| **S7** | Recette transverse (scénario d'acceptation §27 mission bout en bout) + doc FR complète (matrice transitions, diagramme cycle de vie, procédures) | tous |

Tests : exigés DANS chaque lot (pas un lot à part) + recette S7. Versions : un bump mineur au
premier lot puis patchs par lot (numéros fixés aux briefs selon l'état de main).

## 5. Fichiers principaux concernés (prévisionnel)

- Nouveaux : `app/domain/rma/` (constantes, machine à états, règles), `app/domain/models.py`
  (+5 modèles), `app/domain/repositories/rma_*.py`, `app/application/rma/*`,
  `app/web/routes/rma.py` + `app/templates/rma/*`, `app/api/routes/mobile/rma.py` (ou
  extension `mobile_batch`), `app/domain/labels/documents.py` (+`rma_label_pdf`),
  `alembic/versions/0024_rma_module.py`, (S5) migration miroir + lecteurs publics + route `/r/{token}`.
- Modifiés : `permissions.py` (+domaine RMA), `constants.py` (rien ou alias), `config.py`
  (+settings RMA), `mobile_payloads.py` (+capacités), `base.html` (menu), seed migration
  permissions, `mirror_sync.py` (S5), doc.

## 6. Risques identifiés

1. **Périmètre** : c'est une mission de la taille de la mission E (7 lots) — risque de
   collision avec E1-E6 si menées de front (même exécuteur, mêmes fichiers socle). → file
   unique, cf. D1.
2. **Interférence statuts produit** : le recalcul à la clôture touche `update_status` (aucun
   contrôle central) — garder l'écriture via cas d'usage RMA uniquement, ne PAS introduire de
   machine à états globale produits (hors périmètre).
3. **Double flux SAV** : si `demandes_sav` n'est pas articulé (D2), on crée la « seconde
   implémentation concurrente » interdite par SKILL.md §4.1.
4. **Surface publique = niveau 3** (PROJECT_RULES §114) : page token S5 et upload mobile —
   revues renforcées, anti-énumération (patron 410/`portal_asset_id` opaque à respecter).
5. **Mobile** : dépend de la bande passante du duo mobile (D5 en cours) — le backend livre le
   contrat serveur, le Kotlin suit au rythme mobile (risque de décalage MVP §27 points 6-8).
6. Croissance base : LONGBLOB photos (8 Mo × n) dans `apsys_qr` — quota par dossier + suivi
   taille dumps backup.

## 7. Ce qui est CONFORME d'office (pas de décision à prendre)

Numéro généré serveur concurrent-safe non modifiable ; statuts/transitions/résolutions =
listes de la mission ; commentaires internes jamais publics ; blobs en base (pas de chemin
arbitraire possible par construction) ; permissions serveur partout ; aucune donnée interne
dans le QR ; migrations réversibles ; doc FR.

## 8. Décisions PO requises AVANT S1

- **D1 — Place dans la file.** Reco : après E1 au minimum (P0-1 → T1 → E1 → **SAV**), le
  reste de la mission E (E2-E6) s'intercalant selon ta priorité métier SAV vs Legacy.
- **D2 — Sort de `demandes_sav` + formulaire `/sav`.** Reco : le formulaire public reste le
  canal d'entrée « client » ; le module ajoute la liste interne des demandes et la conversion
  demande → dossier RMA (origine `client`) ; pas de suppression de table.
- **D3 — Consultation client (mission §17 « publique ou authentifiée »).** Reco MVP : page
  publique par token via projection miroir (`/r/{token}`, patron BL existant) — c'est l'URL
  du QR de l'étiquette ; la vue « mes dossiers SAV » dans le portail authentifié = V2.
- **D4 — Statut produit.** Reco : réutiliser le statut existant `"SAV"` (≡ `EN_SAV` de la
  mission), `"Réparé"`/`"Réformé"` en sortie — zéro nouveau statut produit.
- **D5 — Reset annuel de la séquence.** La mission dit « peut recommencer » : confirmer
  reset annuel (reco : oui, clé compteur par année).
- **D6 — Étiquette.** Reco : gabarit type J8165 (grande étiquette colis 99×67, 8/planche) ;
  dire si tu veux AUSSI un format A5/A6 « fiche colis » unitaire.
- **D7 — Suppression pièces jointes.** Reco : logique (flag `deleted_at` + audit), jamais
  physique dans la v1.
- **D8 — Réception.** La mission met réception au niveau dossier ET item : reco MVP =
  statut au dossier, dates/état esthétique par item (conforme §6/§15).
