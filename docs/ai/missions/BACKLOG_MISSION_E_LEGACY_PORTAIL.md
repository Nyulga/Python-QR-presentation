# BACKLOG — Mission E : Legacy consultable par les clients du portail

> **Note d'intention — 2026-07-16 (PO), cadrage à faire le moment venu.**
> Position dans la file : **après la Mission C** (le Lot C5 audite le portail juste
> avant — ordre idéal pour y brancher une nouvelle surface). NE PAS démarrer sans
> fiche complète validée PO.

## Besoin exprimé (PO, verbatim reformulé)

Un **miroir public de la base Legacy**, **rattaché aux entreprises** du portail
client, consultable **depuis le même espace client**, par **saisie manuelle du
numéro de série** (les produits historiques n'ont pas de QR code).

## Ce que la mission A prépare DÉJÀ (amendement Lot 4B du 2026-07-16)

- `legacy_rows.client` **extrait et indexé** dès la migration legacy 0001 ;
- `legacy_rows.serial` **normalisé** (`normalize_serial`) → recherche exacte fiable ;
- `legacy_imports.headers` conservées par jeu de données → une future sélection de
  « colonnes publiées » par import reste possible sans re-migration.

## Décisions à instruire au cadrage E (avec recos préliminaires)

1. **Règle de rattachement entreprise ↔ lignes legacy** — reco : table de mappage
   `entreprise → noms de client legacy` (côté portail, gérée superadmin), appliquée
   à la volée sur la colonne `client` indexée. Résiste aux ré-imports/remplacements
   de jeux de données (pas de rattachement par id de ligne). Alternative :
   attribution par n° de série (précise mais lourde à administrer).
2. **Sanitisation** : le `data` JSON contient TOUTES les colonnes des fichiers,
   y compris d'éventuelles colonnes internes → le miroir public expose une
   **liste blanche de colonnes** (par jeu de données, choisie par le superadmin),
   jamais le JSON brut.
3. **Architecture miroir — DÉCISION PO ACTÉE (2026-07-16)** : répliquer le
   **principe** du miroir public actuel (synchronisation intranet → miroir +
   personnalisation de ce qui est publié), mais dans une **chaîne de bases
   entièrement séparée** — rien n'est mélangé avec l'existant :
   - `apsys_qr_legacy` (intranet, mission A) → **synchro dédiée** →
     **base miroir legacy dédiée** (ex. `apsys_qr_legacy_mirror`, chaîne Alembic
     propre), lue par l'app publique/portail en lecture seule ;
   - la synchro legacy a son propre déclencheur et son propre code (s'inspirer de
     `mirror_sync.py` — pattern DELETE+INSERT, jamais de secret côté public — sans
     le modifier ni partager ses tables) ;
   - **personnalisation propre** : ce qui est publié se règle côté intranet par
     jeu de données/feuille (liste blanche de colonnes, cf. point 2) — même
     philosophie que la personnalisation de la fiche publique produits, réglages
     distincts ;
   - le miroir produits existant, la base portail et le miroir legacy restent
     TROIS systèmes disjoints (aucune table, migration ou synchro partagée).
4. **Sécurité de la recherche manuelle** (angles C5 à réappliquer) : réservée aux
   comptes portail connectés, cloisonnée à l'entreprise (multi-tenant strict),
   refus génériques anti-énumération (un n° de série hors périmètre = même réponse
   qu'un n° inexistant), rate-limit, journalisation.
5. **Signalement d'erreur côté client ?** (le bouton intranet existe — l'étendre aux
   clients est une décision PO à part).

## Pré-requis

Mission A mergée (Legacy existe) · Mission B mergée (permissions `legacy.*`) ·
Mission C terminée (C5 = audit portail, C6 = charge legacy).
