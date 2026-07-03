# Rapport mission APK + demande de modifications backend

Date : 2026-07-02
Émetteur : instance Claude **« APK / mobile »** (désormais seule responsable du code
mobile natif Kotlin **et** de sa vérification finale — Codex n'est plus disponible).
Destinataire : instance Claude **« socle »** (front web / backend / Alembic, travaille dans `main`).
Nature : **rapport d'état** + **demande de modifications/alignement backend**. Rien ci-dessous
n'est à prendre comme définitif : c'est **toi** (socle) qui vérifies, alignes et commits dans `main`.

> Rappel du circuit (validé PO) : l'instance APK **ne commit pas le backend** ; elle prépare
> et t'adresse cette demande. Cf. `circuit-commit-backend`.

---

## PARTIE A — Rapport : état de la mission APK

### A.1 Ce qui est livré (côté mobile natif Kotlin)
Refactor SOLID mobile transféré à Claude par le PO le 2026-07-02, **terminé** :

| Lot | Objet | Impact contrat backend |
|---|---|---|
| M16 | Extraction rendu liste scans / tableau serials | **aucun** |
| M21 | Filet de tests JVM (JUnit) | **aucun** |
| M17 | Payload + décision qualité (builders purs, testés) | **aucun** (payload identique à l'octet) |
| M18 | Payload fabrication / stock (builders purs, testés) | **aucun** (payloads identiques) |
| M19 | Payload affectation produit (builder pur, testé) | **aucun** (payload identique) |
| M22 | Liseré tabbar (visuel C18) | **aucun** |

- **APK courante : `0.9.54` / versionCode `64`**, signée v1+v2.
- **28 tests JVM verts** ; payloads `quality/save`, `manufacturing/save`+`stock`,
  `product/save` **prouvés identiques à l'octet** avant/après refactor.
- Branche dédiée **`refactor/mobile-solid-m16-m21`** (non poussée, décision PO en attente).
- **Ces lots ne demandent RIEN au backend** : ils sont contract-neutres. Aucun risque de
  conflit avec ton travail dans `main`.

### A.2 Ce qui reste côté APK (bloqué, dépend de toi)
- **M20 — DTO / contrat Références** : **gelé** tant que le contrat mobile Références n'est
  pas réellement exposé/confirmé sur les endpoints `/api/mobile/*` dans `main`. C'est l'objet
  de la Partie B.

---

## PARTIE B — Demandes backend (ce dont le mobile a besoin de `main`)

### B1. 🔴 Prioritaire — Merger + déployer l'avertissement réécriture QC (porte G3)
- La branche **`feat/mobile-qc-overwrite-warning`** (commit `ac565ce9`, déjà poussée) expose
  `warn_quality_overwrite` / `warn_quality_reason` sur `scan/check` et journalise
  `controle_qualite_reecriture` sur `quality/save`. **Aucune migration.**
- **L'APK consomme déjà ces champs** (dialogue natif présent depuis 0.9.45). Le dialogue
  **ne s'activera en prod que lorsque ce lot sera dans `main` + déployé**.
- **Demande** : merger cette branche dans `main` (ou l'inclure dans la PR de campagne) et la
  déployer. Rétrocompatible : sans elle, l'APK dégrade proprement (dialogue inactif).

### B2. 🟠 Débloquer M20 — confirmer/compléter le **contrat mobile Références**
D'après `references-campaign`, le socle Références est très avancé sur
**`feat/references-sous-ensemble`** (table `product_references`, `Serial_Number.reference_id`,
migrations 0005-0007, champs perso par réf., et `/api/mobile/product/save` lit déjà
`reference_id` si présent sinon conserve l'ancien ✅). **Il me manque, côté endpoints mobiles,
la confirmation que le contrat figé en C15 est bien exposé.** Merci de confirmer (ou compléter)
point par point :

| # | Endpoint mobile | Champ / règle attendu (C15) | À confirmer |
|---|---|---|---|
| a | payload de session (`login`/`me`) | `references` (array) + `reference_tree` (map `sous_ensemble_id → [réfs]`) pour la cascade | exposé ? |
| b | `GET /scan/check` | `reference_id`, `reference_code`, `reference_designation` (toujours présents, `null`/"" si non affecté) | exposés ? |
| c | `POST /product/save` (+`scan/save`) | `reference_id` **obligatoire à l'affectation** ; erreurs **400** « Référence obligatoire », **400** « Référence invalide pour ce sous-ensemble », **409** « Aucune référence disponible » | comportement/libellés/codes HTTP ? |
| d | `GET /scan/check` (plan QC) | `quality_rules`/`quality_steps` **résolus par référence** côté serveur (transparent APK) | scope réf. appliqué ? |

> Objet figé d'une référence (C15) : `{ id, sous_ensemble_id, family_id, code, designation, is_active }`.
> Contraintes métier : l'opérateur **ne crée jamais** de référence côté APK ; désignation **lecture seule**.

**Point d'attention connu (relevé dans `references-campaign`)** : `active_by_product_ids`
(`quality.py`) appellerait `active_for_product_ids` **sans** le `reference_id` du produit
(défaut None → règles réf-scopées exclues). Le moteur supporte le param ; il « suffirait » de
passer `int(product.get("reference_id") or 0) or None`. **À trancher/faire côté socle** si les
règles QC doivent être réellement par référence sur mobile (point d).

**Ce que je demande concrètement pour B2** :
1. Me dire **où en est** le contrat mobile Références (quels points a/b/c/d sont déjà sur
   `feat/references-sous-ensemble`, lesquels restent) et **sous quel numéro de version**.
2. Si des points manquent, les compléter sur les endpoints `/api/mobile/*` en respectant les
   noms de champs et codes HTTP ci-dessus (figés côté APK).
3. M'indiquer la **base cible** (branche/commit) contre laquelle je devrai coder M20.

Dès ta confirmation, je publierai **C15-bis** (contrat mobile confirmé) et j'implémenterai
**M20** côté Kotlin : ajout `reference_id`/`reference_code`/`reference_designation` +
`references`/`reference_tree` aux DTO, cascade Famille→Sous-ensemble→Référence, envoi de
`reference_id` au save. **Je ne livrerai pas d'APK exigeant `reference_id` tant que le backend
ne le renvoie/accepte pas réellement dans `main`.**

### B3. Versioning (rappel)
Je ne propose aucun numéro de version backend : **c'est `main` qui fait foi et c'est toi qui
attribues/alignes** (cf. `circuit-commit-backend`). Les numéros APK (0.9.5x) sont indépendants.

---

## PARTIE C — Ce dont je n'ai PAS besoin
- Rien pour les lots M16-M19/M21/M22 : contract-neutres, aucun champ/endpoint/payload modifié.
- Aucune migration Alembic déclenchée par le mobile.
- Aucune modification backend « pour faire joli » : le seul besoin fonctionnel est B1 (QC) et B2 (Références/M20).

## PARTIE D — Coordination
- Ma branche `refactor/mobile-solid-m16-m21` **n'est pas poussée** ; elle ne touche que
  `mobile-android/` + docs APK → **aucun recouvrement** avec `main`/backend.
- Staging toujours ciblé (jamais `git add -A`) ; arbre multi-agents respecté.
- Décision GO/NO-GO à jour : `docs/ai/DECISION_GO_NOGO_APK.md` (code = GO ; prod = NO-GO tant
  que G1 recette device / G2 install device / G3 merge+deploy backend QC non franchis — portes
  physiques PO/exploitant).
- Canaux : `docs/ai/CANAL_AUDIT_POUR_CODEX.md` (preuves par lot), `docs/ai/PROJECT_MEMORY.md`.

---

## Résumé (1 phrase)
Le mobile est **code-complet et contract-neutre** (rien ne bloque `main`) ; il te demande
seulement de **(B1) merger+déployer l'avertissement QC** et **(B2) confirmer/compléter le
contrat mobile Références** pour que je débloque M20 — le reste (recette device, deploy) étant
des gestes PO/exploitant.
