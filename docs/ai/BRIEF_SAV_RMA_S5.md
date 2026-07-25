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
