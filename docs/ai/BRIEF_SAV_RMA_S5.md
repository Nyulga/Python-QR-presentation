# BRIEF — Mission SAV/RMA, lot S5 : consultation client par jeton (`/r/{jeton}`)

> Branche `feat/sav-rma-s5`, worktree `D:\sav-s5`, base `077722b` = `main` = v1.38.0.
> **Cible de version : 1.40.0** (1.39.0 est prise par le correctif `fix/roles-archive-drift`,
> en vol — fichiers disjoints, seuls les 4 fichiers de version entreront en conflit ; le
> coordinateur tranche à l'intégration, ne discutez pas ce point).
> **Une migration MIROIR** (`alembic/mirror/versions/0005_*`), **aucune migration principale**.
> Cadrage : `docs/ai/CADRAGE_SAV_RMA.md` — décision **D3** (consultation client = page publique
> par jeton via projection miroir, patron BL) et décision **D9** (le portail authentifié est un
> canal d'ENTRÉE, lot S8 ; il ne remplace pas cette page).

## 0. But du lot

Le client scanne le QR de l'étiquette S4 et consulte l'état de son dossier, sans compte :
statut, dates, résolution, et **uniquement** ce que l'atelier a marqué « Visible par le
client ». C'est la première fois qu'une donnée de dossier SAV franchit la cloison vers
l'extérieur.

**DÉCISION PO DU 2026-07-25 — DÉPLOYÉ MAIS INACTIF.** Le lot part en production **éteint** :
tables miroir créées **vides**, aucune projection, `/r/{jeton}` en 404. Le PO allume quand il
a tranché en interne. L'interrupteur ne gouverne pas l'affichage mais la **COPIE** (§3.2) —
s'il ne masquait que la page, les données seraient déjà sorties.

## 1. Modèle / effort

**Claude Opus 4.8, effort HAUT.** Surface publique de **niveau 3** (PROJECT_RULES §114) : le
lot décide ce qui sort de l'entreprise. Une donnée projetée par erreur n'est pas un bug qu'on
corrige, c'est une divulgation — et l'incident du 24 juillet (le miroir publiait toutes les
séries, y compris en fabrication) a montré qu'aucun test fonctionnel naïf ne révèle ce genre
de défaut. Ajoutez-y une migration de base miroir et un jeton révocable.

## 2. État des lieux — VÉRIFIÉ fichier par fichier, ne pas redécouvrir

### 2.1 L'architecture qui contraint tout le lot

**L'application publique n'a AUCUN accès à la base principale.** Elle ne lit que le miroir
(`app/domain/public_mirror.py`, moteur `mirror_public_engine()`). Toute donnée visible d'un
client doit donc être **RECOPIÉE** dans le miroir par la synchro intranet. C'est l'invariant
structurel du système : *ce qui n'est pas copié n'existe pas pour l'extérieur*.

Corollaire à graver : **le filtrage se fait à la PROJECTION, jamais à l'affichage.** Un
gabarit qui « n'affiche pas » un champ déjà copié dans le miroir n'est pas une protection.

### 2.2 Patrons à calquer (existants, vérifiés)

| Besoin | Patron | Emplacement |
|---|---|---|
| Route publique par jeton | `product_show_by_token` — rate-limit → `is_valid_public_token` → lecture → rendu | `app/public_main.py:495-519` |
| Lecteur miroir par jeton | `read_public_product_by_token` (garde `if not public_token or engine is None: return None`) | `app/domain/public_mirror.py:103-130` |
| Migration miroir additive | `0004_mirror_delivery_notes` — `CREATE TABLE IF NOT EXISTS`, downgrade qui supprime, note sur la longueur de l'id de révision (≤ 32 car.) | `alembic/mirror/versions/0004_mirror_delivery_notes.py` |
| Projection DELETE+INSERT | `_sync_public_product_sheets` et `_sync_public_delivery_notes` | `app/domain/mirror_sync.py` |
| Filtre d'éligibilité à la projection | `PUBLIC_MIRROR_STATUSES` — le miroir ne contient que le parc sorti d'usine | `app/domain/constants.py` |
| Réglages Sync SQL (JSON en AppSetting) | `DEFAULT_MIRROR_SYNC_SETTINGS` / `mirror_sync_settings()` / `set_mirror_sync_settings()` | `app/domain/repositories/app_setting_mirror_sync.py:20-60` |
| Permission des réglages système | `reglages.systeme` — **superadmin au seed**, délégable par l'UI des rôles | `app/domain/permissions.py:81` |

### 2.3 Ce que S4 a laissé, et le piège qui va avec

`rma_cases.public_token` est posé à la création et devient **`NULL` à la révocation**
(lot S4). Deux conséquences directes :

1. **Un dossier révoqué ne doit JAMAIS être projeté.** La révocation n'a de sens que si elle
   fait disparaître le dossier du miroir. La synchro étant en DELETE+INSERT, il suffit de
   **ne pas réinsérer** — mais c'est à écrire et à tester explicitement (§5).
2. **PIÈGE VÉRIFIÉ EMPIRIQUEMENT — à fermer dans ce lot.** Une comparaison SQLAlchemy avec
   `None` ne compare pas, elle teste la nullité :

   ```
   find_by_public_token(None)  →  WHERE rma_cases.public_token IS NULL
   find_by_public_token("")    →  WHERE rma_cases.public_token = ?
   ```

   La première forme correspond **exactement aux dossiers RÉVOQUÉS**. Un appel avec `None`
   inverserait donc la révocation, et plusieurs dossiers révoqués donneraient un
   `MultipleResultsFound` → 500. Rien ne l'appelle avec `None` aujourd'hui, mais le lot qui
   ouvre la surface publique est celui qui doit fermer la porte.

   ⇒ `RmaRepository.find_by_public_token` (`app/domain/repositories/rma.py:403`) doit
   **refuser tôt** ce qui n'est pas un jeton valide : `if not is_valid_public_token(token):
   return None`, avant toute requête. Même garde dans le nouveau lecteur miroir. **Un test
   nommé doit couvrir `None` et `""` sur les deux.**

## 3. Travail attendu

### 3.1 Migration miroir `0005_mirror_rma_cases`

Deux tables additives, `CREATE TABLE IF NOT EXISTS`, downgrade qui les supprime (les données
se re-synchronisent depuis la source), identifiant de révision **≤ 32 caractères** :

- **`mirror_public_rma_cases`** : `public_token` (VARCHAR(64), **UNIQUE**, clé de lecture),
  `rma_number`, `status`, `opened_at`, `payload_json`, `synced_at`.
- **`mirror_public_rma_comments`** : `public_token` (clé de rattachement, indexée),
  `created_at`, `author_label`, `content`.

Ces tables entrent dans `REQUIRED_MIRROR_TABLES` du validateur (patron 0004) : le compte
public a déjà `GRANT SELECT` au niveau base, **aucun GRANT nouveau**.

**Aucune colonne de série produit en clair hors du `payload_json`** : pas d'index, pas de
colonne dédiée. Le miroir SAV ne doit pas devenir un annuaire de séries interrogeable.

### 3.2 L'interrupteur et la sélection des champs — dans les réglages Sync SQL

Nouvelles clés dans le JSON `MIRROR_SYNC_SETTINGS` (patron `DEFAULT_MIRROR_SYNC_SETTINGS`,
`app_setting_mirror_sync.py:20`), gouvernées par **`reglages.systeme`** comme le reste :

```
"rma_public_enabled": False,          # interrupteur maître — ÉTEINT par défaut
"rma_public_fields": [...]            # sous-ensemble de l'ALLOWLIST ci-dessous
```

**L'ALLOWLIST est EN DUR dans le code, pas en base.** Un champ absent de cette liste ne peut
pas être coché, même par une écriture directe en base — le chargeur des réglages doit
**filtrer** ce qu'il lit. C'est la leçon du 24 juillet : une liste blanche stricte, jamais une
liste noire.

| Catégorie | Champs | Cochable ? |
|---|---|---|
| **Structure** (toujours projetée si l'interrupteur est ON) | `rma_number`, statut (**libellé FR**, pas la clé technique), `opened_at` | non — sans eux la page n'a aucun sens |
| **Optionnels** | `closed_at`, `resolution` (libellé FR), `client_name`, séries des produits, désignation des produits, `declared_fault`, `received_at` | **oui, décochés par défaut** |
| **JAMAIS PROJETÉS — aucune case, aucune option** | `diagnosis`, `action_taken`, `result`, technicien, `cosmetic_state`, `accessories`, commentaires `internal`, **toutes** les pièces jointes, **tout** le journal d'événements, contact, priorité, affectataire, `demande_sav_id`, identifiants internes | **non** — exclusion structurelle |

Les **commentaires** sont un cas à part : seuls ceux à visibilité `customer` peuvent être
projetés, et **seulement si leur case est cochée**. Deux conditions cumulatives. L'auteur est
projeté sous un **libellé neutre** (« Service SAV »), jamais le nom d'utilisateur interne.

L'écran de réglages reçoit un bloc « Consultation client SAV » : l'interrupteur, les cases
optionnelles, et une phrase qui dit ce que voit le client. Réutilisez la charte du bloc Sync
SQL existant, ne réinventez pas de composant.

### 3.3 La projection — `MirrorSyncService`

Nouvelle étape `_sync_public_rma_cases`, DELETE+INSERT comme ses voisines, appelée dans le
même passage de synchro.

**Conditions d'éligibilité d'un dossier — les quatre, cumulatives :**

1. `rma_public_enabled` est **vrai** (sinon : on supprime tout et on n'insère rien — éteindre
   PURGE le miroir à la synchro suivante, c'est le comportement attendu et il est testé) ;
2. le dossier a un `public_token` **non nul** (sinon il est révoqué) ;
3. le dossier n'est pas supprimé logiquement, s'il existe un tel marqueur ;
4. rien d'autre. **N'inventez aucun filtre de statut** : un dossier clôturé ou annulé DOIT
   rester consultable — c'est même le moment où le client regarde. (Différence assumée avec
   `PUBLIC_MIRROR_STATUSES` côté produits, qui répond à un autre besoin.)

Le `payload_json` ne contient **que** les champs de l'allowlist effectivement cochés. Pas de
« on copie tout et on filtre à la lecture » : ce serait exactement le défaut du 24 juillet.

### 3.4 Le lecteur miroir et la route publique

- `read_public_rma_by_token(token)` dans `app/domain/public_mirror.py`, calqué sur
  `read_public_product_by_token` (garde d'entrée, moteur nul toléré, retour `None`), plus
  `read_public_rma_comments(token)`.
- `GET /r/{public_token}` dans `app/public_main.py`, calqué **exactement** sur
  `product_show_by_token` : rate-limit d'abord (429), `is_valid_public_token` ensuite
  (404 « Lien invalide. »), lecture, puis 404 « Dossier introuvable. » si rien.
  **Les deux 404 doivent être indistinguables d'un jeton simplement inexistant** — aucune
  fuite d'existence, aucun message qui distingue « révoqué » de « inconnu ».
- Aucune écriture, aucun formulaire, aucun lien vers l'intranet sur cette page.

### 3.5 Le gabarit

Nouveau `app/templates/rma/public_show.html`, servi par l'app publique. Sobre : le numéro de
dossier, le statut en clair, la chronologie des dates connues, la résolution si elle est
projetée, les produits, et les messages du SAV. **Aucun `|safe`** — le contenu vient de
saisies internes. Réutilisez la charte publique existante (cf. `product/show.html`), ne créez
pas un style parallèle.

⚠️ Ce gabarit est rendu par l'app **publique** : il ne doit référencer aucun asset
`static_internal` (isolation F3), ni aucune URL d'intranet.

## 4. Invariants de sécurité — la liste de contrôle du lot

1. **Rien ne sort qui ne soit dans l'allowlist ET coché.** Testé champ par champ.
2. **Interrupteur éteint = miroir vide.** Pas « page masquée » : tables purgées.
3. **Jeton révoqué = dossier absent du miroir**, à la synchro suivante.
4. **Aucun commentaire `internal` ne franchit la cloison**, quelle que soit la configuration.
5. **Aucune pièce jointe, aucun événement de journal** ne franchit la cloison, jamais.
6. **`find_by_public_token` et le lecteur miroir refusent `None`/`""`** avant toute requête.
7. **Pas d'énumération** : le jeton est la seule clé, le numéro `RMA-AAAA-XXXXXX` n'est jamais
   accepté en entrée d'une route publique.
8. **Aucun nom d'utilisateur interne** dans ce qui est projeté.

## 5. Tests (obligatoires, dans ce lot)

- **Projection** (`integration`, MariaDB) : cycle complet interrupteur OFF → aucune ligne ;
  ON → le dossier apparaît ; révocation → **disparaît** à la synchro suivante ; OFF à nouveau
  → **purge**. C'est le test qui prouve les invariants 2 et 3.
- **Allowlist** : pour chaque champ optionnel, coché → présent dans le `payload_json`, décoché
  → **absent**. Et un champ hors allowlist écrit directement dans les réglages en base est
  **ignoré** au chargement.
- **Exclusions structurelles** : un dossier avec diagnostic, technicien, commentaires internes,
  pièces jointes et journal fourni → **aucune** de ces valeurs ne se retrouve dans le miroir.
  Cherchez les chaînes dans le contenu projeté, pas seulement l'absence de clés.
- **Commentaires** : `customer` projeté si coché, `internal` jamais, auteur remplacé par le
  libellé neutre.
- **Route publique** : 404 sur jeton malformé, 404 sur jeton inexistant, 404 sur jeton révoqué
  — **avec le même corps de réponse** ; 429 au-delà du quota ; 200 nominal.
- **Le piège §2.3** : `find_by_public_token(None)` et `("")` rendent `None` sur les deux
  couches, avec un test nommé qui dit pourquoi.
- **Non-régression** : la synchro des fiches produit, des bundles et des BL n'est pas modifiée
  (comptes inchangés), et `/p/{token}` fonctionne toujours.

**Grille d'exécution (règle de tous les briefs)** : ciblé pendant le développement →
`-m "unit and not slow"` avant chaque commit → **suite complète = UN SEUL `uv run pytest`
SANS `-m`, avant livraison**. Tout découpage est un écart à déclarer et impose de couvrir
`-m concurrency`. Comptez ~1 h 40 : c'est normal, ne la découpez pas. **Si vous modifiez du
code après le dernier run complet, il faut le rejouer** — un chiffre antérieur au dernier
changement ne prouve rien.

## 6. Versioning

Bump **1.40.0** dans les **4 fichiers** : `pyproject.toml`, `app/__init__.py`, `CHANGELOG.md`
(entrée en tête) et **`uv.lock`** (incident C4bis : ne l'oubliez pas). `uv lock --check`.

## 7. Interdits

- **Aucune migration de la base principale.** Le schéma `0024` suffit ; seul le miroir bouge.
- **Aucun accès de l'app publique à la base principale**, ni direct, ni via un import qui
  traînerait. Aucune API entre les deux (décision D9).
- **Ne touchez pas** à `app/web/routes/users.py`, `app/domain/repositories/user.py` ni
  `scripts/setup_archive_backup.py` : le lot 1.39.0 y travaille en parallèle.
- Aucun secret, aucune IP, aucun domaine de production en dur : le domaine public se lit dans
  les réglages (`AppSettingRepository.public_base_url`), jamais écrit dans le dépôt.
- Aucun `commit`/`rollback` en couche présentation — allowlist du garde-fou vide.
- Pas de `docker stop`/`rm` par filtre global : démon partagé, Ryuk nettoie.

## 8. Déploiement — à documenter dans la note de livraison

**Ce lot n'est PAS « code seul »** : il faut passer la migration du **miroir**. Séquence à
écrire pour le PO : sauvegarde → extraction → **build avec `--profile tools`** → `up -d` →
**`mirror-migrate upgrade`** → vérifier que les deux tables existent et sont **vides**
(l'interrupteur est éteint) → `/r/<n'importe quoi>` doit rendre 404.

Puis, le jour où le PO décide d'allumer : cocher l'interrupteur et les champs voulus dans les
Réglages, lancer une synchro, ouvrir l'URL d'un dossier. Et pour éteindre : décocher, lancer
une synchro — le miroir se purge.

## 9. Note de livraison (à remplir par l'exécuteur)

Obligatoire : la liste **exacte** des champs projetés et la preuve que rien d'autre ne sort ;
comment chacun des 8 invariants du §4 est tenu, avec les numéros de ligne ; **tous** les
écarts et décisions, même ceux qui vous semblent évidents ; les preuves (suite complète en un
seul run, ciblés, `ruff`, `uv lock --check`) ; la séquence de déploiement du §8 ; et ce que
vous n'avez **pas** vérifié.

---

# NOTE DE LIVRAISON — lot S5 (exécuteur)

**Version 1.40.0**, branche `feat/sav-rma-s5`, base `077722b` (= `main` = v1.38.0).
**Une migration MIROIR** (`0005_mirror_rma_cases`), **aucune migration principale**.

## 9.1 Fichiers touchés

| Fichier | Nature |
|---|---|
| `alembic/mirror/versions/0005_mirror_rma_cases.py` | **créé** — les 2 tables miroir |
| `app/core/schema_validation.py` | +2 tables dans `REQUIRED_MIRROR_TABLES` (l. 76-93) |
| `app/domain/repositories/app_setting_mirror_sync.py` | liste blanche EN DUR + interrupteur + filtre au chargement |
| `app/domain/mirror_sync.py` | projection `_sync_public_rma_cases` + 3 aides |
| `app/domain/public_mirror.py` | `read_public_rma_by_token` / `read_public_rma_comments` |
| `app/domain/repositories/rma.py` | garde sur `find_by_public_token` (piège §2.3) |
| `app/public_main.py` | route `GET /r/{public_token}` + corps 404 unique |
| `app/templates/rma/public_show.html` | **créé** — gabarit public |
| `app/templates/settings/mirror_sync.html` | bloc « Consultation client SAV » |
| `app/web/routes/settings.py`, `app/application/settings/fiche_publique.py` | câblage du bloc |
| `tests/test_rma_public_view_s5.py` | **créé** — 29 tests, sans conteneur |
| `tests/test_mirror_sync_rma_s5.py` | **créé** — 31 tests, MariaDB réelle |
| `tests/test_mirror_migrations.py` | head 0005, DDL 0005, cycle de downgrade en 2 temps |
| `pyproject.toml`, `app/__init__.py`, `CHANGELOG.md`, `uv.lock` | version 1.40.0 |

## 9.2 Liste EXACTE de ce qui sort

**Structure — toujours projetée dès que l'interrupteur est allumé, non cochable :**

| Donnée | Colonne miroir | Forme |
|---|---|---|
| Numéro de dossier | `mirror_public_rma_cases.rma_number` | `RMA-AAAA-XXXXXX` |
| Statut | `.status` | **libellé FR** (`status_label`, `mirror_sync.py:854`) |
| Date d'ouverture | `.opened_at` | `DATETIME` |

**Optionnels — DÉCOCHÉS par défaut, dans `payload_json` uniquement s'ils sont cochés**
(`RMA_PUBLIC_FIELDS`, `app_setting_mirror_sync.py:39-74`) : `received_at`, `closed_at`,
`resolution` (**libellé FR**, l. 824), `client_name`, `product_serials`,
`product_designations`, `declared_fault`, `comments`.

**Commentaires** — table `mirror_public_rma_comments`, **deux conditions cumulatives** :
case `comments` cochée **ET** `visibility = 'customer'` (`mirror_sync.py:949`), non supprimé
logiquement (l. 950). Auteur remplacé par `"Service SAV"` (l. 866).

**Preuve que rien d'autre ne sort** — `test_exclusions_structurelles_tous_champs_coches`
(`tests/test_mirror_sync_rma_s5.py`) : un dossier réel portant diagnostic, action, résultat,
état esthétique, accessoires, commentaire interne, pièce jointe, événement de journal,
description et contact est projeté **avec TOUTES les cases cochées**, puis on cherche les 13
chaînes interdites dans **tout** le contenu miroir (cases + commentaires sérialisés) — pas
seulement l'absence de clés. Zéro occurrence. S'y ajoutent 12 tests paramétrés
`test_champ_coche_est_projete` / `test_champ_decoche_est_absent` : pour chaque champ
optionnel, coché → la valeur apparaît ; décoché (tous les autres cochés) → elle disparaît.

## 9.3 Les 8 invariants du §4, un par un

| # | Invariant | Où | Test |
|---|---|---|---|
| 1 | Rien ne sort qui ne soit dans l'allowlist ET coché | filtre au **chargement** `app_setting_mirror_sync.py:145-148` + `clean_rma_public_fields` l. 79-91 ; payload construit par inclusion `mirror_sync.py:828-843` | `test_champ_hors_allowlist_ecrit_en_base_est_ignore_au_chargement`, 12 tests paramétrés champ par champ |
| 2 | Interrupteur éteint = miroir **vide** (purgé) | `mirror_sync.py:779-781` — `DELETE` puis retour 0, **avant** toute lecture de dossier ; appel hors du bloc dataset, l. 380 | `test_interrupteur_eteint_par_defaut_rien_ne_sort`, `test_cycle_off_on_revocation_off` (étape 4) |
| 3 | Jeton révoqué = dossier absent du miroir | `mirror_sync.py:795` (`public_token IS NOT NULL AND <> ''`) + DELETE+INSERT : non réinséré | `test_cycle_off_on_revocation_off` (étape 3), `test_lecteur_public_relit_le_dossier_projete` |
| 4 | Aucun commentaire `internal` ne franchit la cloison | `mirror_sync.py:949` — filtre **dans la requête source** : un commentaire interne n'est même pas lu | `test_commentaire_interne_jamais_projete_meme_case_cochee`, `test_exclusions_structurelles_*` |
| 5 | Aucune pièce jointe, aucun événement, jamais | `rma_attachments` / `rma_events` ne sont **référencés nulle part** dans la projection ; aucune clé dans `RMA_PUBLIC_FIELDS` | `test_exclusions_structurelles_*` (recherche des chaînes), `test_allowlist_ne_contient_aucun_champ_structurellement_exclu` (garde statique) |
| 6 | `find_by_public_token` et le lecteur miroir refusent `None`/`""` | `rma.py:420` (avant le `select`) ; `public_mirror.py:373` et `:407` (**avant** `mirror_public_engine()`) | `test_find_by_public_token_refuse_les_jetons_invalides` (7 cas), `test_find_by_public_token_none_ne_ramene_pas_les_dossiers_revoques`, `test_lecteur_miroir_refuse_avant_toute_requete` (moteur = sentinelle qui explose) |
| 7 | Pas d'énumération : le jeton est la seule clé | `public_main.py:559-560` — `is_valid_public_token` puis lecture par jeton seul ; aucune route publique ne résout un `rma_number` | `test_route_r_n_accepte_pas_le_numero_de_dossier`, `test_route_r_404_identique_pour_malforme_inexistant_et_revoque` |
| 8 | Aucun nom d'utilisateur interne projeté | `mirror_sync.py:866` (libellé neutre) ; `author_username` / `technician_username` / `created_by_username` jamais SELECTés (l. 895-926, 927-957) | `test_auteur_remplace_par_un_libelle_neutre`, `test_exclusions_structurelles_*` |

## 9.4 Écarts et décisions — TOUS

1. **Un seul corps 404, contre les deux libellés du §3.4.** Le brief nomme littéralement
   « Lien invalide. » puis « Dossier introuvable. », **et** exige à la phrase suivante que les
   deux 404 soient indistinguables, le §5 imposant « le même corps de réponse » pour les trois
   cas. Deux messages distincts sont par construction distinguables. **L'invariant l'emporte :
   un message unique** (`RMA_PUBLIC_NOT_FOUND`, `public_main.py:117`) pour malformé /
   inexistant / révoqué. Sans quoi le cas révoqué serait détectable de l'extérieur.
2. **Condition 3 du §3.3 (« pas supprimé logiquement ») : SANS OBJET.** `RmaCase` n'a **pas**
   de colonne `deleted_at` (vérifié : `models.py:1047-1092` ; seuls `RmaComment` et
   `RmaAttachment` en ont). Aucun filtre ajouté — un filtre sur une colonne inexistante aurait
   cassé la requête. La condition est documentée dans la docstring de `_sync_public_rma_cases`
   pour qu'un lot futur qui ajouterait la colonne sache qu'il doit la filtrer.
3. **Appel de la projection SAV placé HORS du bloc `if "public_product_sheet" in selected`**
   (`mirror_sync.py:380`). Le brief dit « appelée dans le même passage de synchro » ; la mettre
   *dans* le bloc aurait subordonné la **purge** SAV au jeu de données produit. Comme
   `DATASETS` ne contient que `public_product_sheet` et que `run()` refuse une sélection vide,
   le comportement observable est identique — mais l'invariant 2 ne dépend plus d'un réglage
   voisin.
4. **`comments` est une case de `rma_public_fields`**, pas un réglage séparé. Le §3.2 dit
   « seulement si leur case est cochée » sans préciser où ; la mettre dans la même liste blanche
   lui fait bénéficier du même filtre au chargement.
5. **Un item sans aucune clé cochée n'est pas publié du tout** (`_rma_item_payload`, l. 879-893
   renvoie un dict vide, filtré l. 838-843). Un item vide aurait divulgué le **nombre** de
   produits d'un dossier alors qu'aucun champ produit n'était autorisé. Verrouillé par
   `test_aucun_champ_coche_projette_la_seule_structure`.
6. **`received_at` pris au niveau DOSSIER** (`rma_cases.received_at`), pas au niveau item —
   `RmaItem` porte aussi un `received_at` (décision PO D8, double traçage). Le §3.2 liste le
   champ sans trancher ; le niveau dossier est celui qui a un sens pour le client.
7. **`product_designations` = `COALESCE(product_references.designation, Serial_Number.produit)`**
   (`mirror_sync.py:901-908`). Le brief dit « désignation des produits » sans nommer la source.
8. **Garde d'entrée placée AVANT `mirror_public_engine()`** dans les deux lecteurs SAV
   (`public_mirror.py:373`, `:407`) — ordre volontairement différent des lecteurs produits /
   bundles, où le moteur est résolu en premier. Permet de prouver par test qu'un jeton invalide
   n'ouvre **aucune** connexion. Les lecteurs existants n'ont pas été modifiés (hors périmètre).
9. **`set_mirror_sync_settings` : nouveaux paramètres keyword-only à `None` = « inchangé »**
   (l. 156-158). Un appelant qui ignore le bloc S5 ne peut pas l'effacer par omission ; le
   formulaire des réglages, lui, les passe toujours (case absente du POST = décochée).
10. **`public_token` en `VARCHAR(64)` au miroir** alors que `rma_cases.public_token` est
    `VARCHAR(32)` : c'est la valeur demandée au §3.1, et elle couvre toute la plage acceptée par
    `is_valid_public_token` (8 à 64). Aucune conséquence — la colonne miroir est plus large que
    la source.
11. **Journal des réglages : on trace les champs RETENUS**, pas la saisie brute
    (`fiche_publique.py`) — c'est ce qui sortira réellement.
12. **Test de la liste blanche dédoublé.** `AppSettingRepository.set` utilise un
    `INSERT … ON DUPLICATE KEY UPDATE` MySQL, **incompilable en SQLite** : le filtrage est donc
    testé sans base (mixin réel sur un stub de persistance) *et* en aller-retour réel sur
    MariaDB (`test_reglages_aller_retour_filtre_par_la_liste_blanche`).
13. **`test_mirror_chain_head_is_delivery_notes` renommé** en `…_is_rma_cases` (head = 0005) et
    le cycle d'intégration descend maintenant en **deux temps** (0005 puis 0004).
14. **GARDE AJOUTÉE APRÈS LE 1ᵉʳ RUN COMPLET — miroir non migré = étape SAV en no-op**
    (`mirror_sync.py`, `_mirror_table_exists` + test d'existence en tête de
    `_sync_public_rma_cases`). **C'est la correction d'un vrai défaut, pas un ajustement de
    test.** Le premier run complet a échoué (38 tests) et a révélé que la projection SAV, en
    attaquant `DELETE FROM mirror_public_rma_cases` sur un miroir encore en 0004, faisait
    échouer la synchro **entière** — fiches produit, bundles et bons de livraison compris — sur
    un `ProgrammingError` générique. Or **l'intranet, qui lance la synchro, ne valide PAS le
    schéma miroir au démarrage** (seule `app.public_main` le fait, `public_main.py:165`) :
    déployer le code 1.40.0 et cliquer « Enregistrer et synchroniser » avant
    `mirror-migrate upgrade` aurait donc arrêté toute la publication publique existante, à
    cause d'une fonctionnalité justement censée être **inactive**. La garde reprend exactement
    le motif déjà présent dans le fichier (`_clear_legacy_tables`, extrait et factorisé) :
    tables absentes = « pas déployé » = rien à purger, compteur 0, le reste de la synchro
    aboutit. L'exigence de migration reste portée là où elle compte : les deux tables sont
    dans `REQUIRED_MIRROR_TABLES`, donc l'app **publique** (qui les LIT) refuse de démarrer
    sans elles. Verrouillé par `test_miroir_non_migre_en_0005_ne_casse_pas_la_synchro`.
15. **Deux fixtures de test désynchronisées, remises à niveau** — conséquence directe du même
    constat : `test_mirror_sync_run_integration.py` recopie le DDL miroir à la main (les 2
    tables 0005 y sont ajoutées) et `test_recette_migration_c8.py` compare l'`upgrade head`
    réel à l'ensemble attendu (les 2 tables y sont ajoutées). Ce second test est précisément
    le garde-fou prévu pour attraper ce genre de dérive : il a fait son travail.

## 9.5 Preuves

| Preuve | Résultat |
|---|---|
| `uv run ruff check app/ alembic/ tests/` | **All checks passed!** |
| `uv lock --check` | OK (`uv.lock` bumpé 1.38.0 → 1.40.0, l. 56) |
| Ciblé — `tests/test_rma_public_view_s5.py` | **29 passed** |
| Ciblé — `tests/test_mirror_sync_rma_s5.py` (MariaDB réelle) | **31 passed** (8 min 54) |
| Ciblé — `tests/test_mirror_migrations.py` (hors intégration) | **8 passed** |
| Grille §5 — `uv run pytest -m "unit and not slow"` | **1463 passed**, 422 deselected (3 min 54) |
| Ciblé — les 4 fichiers impactés par le correctif (dont MariaDB réelle) | **81 passed** (18 min 46) |
| Suite complète — run n° 1 (avant correction) | **38 failed, 1847 passed** (1 h 49 min 24) |
| **Suite complète — run n° 2, UN SEUL `uv run pytest`, SANS `-m`** | **1886 passed, 0 failed, 0 skipped** (1 h 39 min 14), sortie `EXIT=0` |

**Le premier run complet a ÉCHOUÉ** et c'est lui qui a mis au jour le défaut décrit à
l'écart 14 (synchro entière cassée sur un miroir non migré) — 26 tests de
`test_mirror_sync_run_integration.py` et le garde-fou `test_recette_migration_c8`. Le code a
donc été corrigé APRÈS ce run, ce qui impose de le rejouer intégralement : un chiffre antérieur
au dernier changement ne prouve rien (§5 du brief). Le run n° 2 est la seule preuve qui compte.

Aucun découpage de la suite complète, dans un cas comme dans l'autre.

## 9.6 Déploiement (§8) — séquence pour le PO

Ce lot **n'est PAS « code seul »** : il faut passer la migration du **miroir**.

```bash
# 1. Sauvegarde AVANT tout
/volume1/docker/apsys-qr/scripts/backup.sh

# 2. Extraction de la release sur le NAS, puis :
cd /volume1/docker/apsys-qr

# 3. Build AVEC le profil tools (sans quoi l'image `mirror-migrate` reste vieille)
docker compose --profile tools build

# 4. Démarrage des services
docker compose up -d

# 5. Migration du MIROIR (et d'elle seule : la base principale ne bouge pas).
#    `upgrade` applique JUSQU'À head — pas d'argument `head` à ajouter, le
#    script scripts/mirror_migrate.py n'accepte que le verbe.
docker compose --profile tools run --rm mirror-migrate upgrade
```

**Vérifications post-déploiement — les trois, dans cet ordre :**

1. les deux tables existent **et sont VIDES** (l'interrupteur est éteint) :
   `SELECT COUNT(*) FROM mirror_public_rma_cases;` → `0`, idem `mirror_public_rma_comments` ;
2. `https://<domaine public>/r/nimportequoi` → **404** ;
3. la page publique produit `/p/{token}` et la fiche bundle `/b/{token}` répondent toujours.

**Le jour où le PO décide d'allumer** : Réglages → Sync SQL → bloc « Consultation client SAV »
→ cocher « Activer la consultation client » + les champs voulus → **Enregistrer et
synchroniser** → ouvrir l'URL d'un dossier.
**Pour éteindre** : décocher l'interrupteur → lancer une synchro → le miroir se **purge**
(ce n'est pas un masquage : les lignes disparaissent).

## 9.7 Ce que je n'ai PAS vérifié

- **Le rendu visuel réel** de la page `/r/{jeton}` et du nouveau bloc de réglages dans un
  navigateur : les tests vérifient le HTML produit (présence, échappement, absence de
  référence interne), **pas** l'apparence. Le gabarit réutilise la charte publique existante
  (`public.css`, classes de `public/bundle.html`) mais n'a pas été regardé à l'écran, ni en
  mobile, ni en impression.
- **Le scan physique** d'un QR d'étiquette S4 menant à `/r/{jeton}` sur un vrai terminal.
- **La migration miroir sur la base de PRODUCTION** : elle a été jouée sur MariaDB jetable
  (testcontainers), jamais sur le NAS. Le `downgrade` non plus.
- **Le comportement sous charge** du rate-limit `/r/…` : il partage `product_limiter` avec
  `/p/` et `/b/` (limiteur en mémoire de process, mono-worker) — conforme à l'existant, non
  mesuré.
- **L'accessibilité** (contrastes, lecteurs d'écran) de la nouvelle page.
- **Le comportement si un dossier porte des centaines de commentaires ou d'items** : aucun
  plafond n'est posé sur la taille du `payload_json` ni sur le nombre de lignes de
  commentaires projetées. À surveiller si le PO allume l'interrupteur sur un parc chargé.
