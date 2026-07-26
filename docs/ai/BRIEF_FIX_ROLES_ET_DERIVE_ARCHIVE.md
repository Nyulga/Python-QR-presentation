# BRIEF — Rôles sur mesure utilisables : dérive de type dans l'archive + gestion des rôles

> Branche `fix/roles-archive-drift`, worktree `D:\fix-roles-archive`, base `60404ba` = `main`
> = v1.37.0. **Cible de version : 1.39.0** (le lot SAV S4 est en vol et a déjà pris 1.38.0 ;
> si l'ordre de merge s'inverse, le coordinateur renumérote — ne discutez pas ce point).
> **Aucune migration Alembic** (voir §3.4). Fichiers disjoints de S4 : aucun conflit attendu
> en dehors des 4 fichiers de version.

## 0. But du lot

Le PO a créé un rôle sur mesure (`Manager`) puis a voulu y affecter un compte. **Erreur 500 en
production** (incident `5907bebaed46`, journal des bugs #4, 2 occurrences, v1.37.0) :

```
(pymysql.err.DataError) (1265, "Data truncated for column 'role' at row 1")
[SQL: INSERT INTO users (username, password_hash, role, ...) ...]
[parameters: {... 'role': 'Manager' ...}]
```

Conséquence métier : **on peut créer des rôles sur mesure, mais on ne peut y affecter
personne.** Le RBAC personnalisable livré par la mission B est donc inutilisable en pratique.

Ce lot fait deux choses :

- **Partie A** — corriger la cause (dérive de type entre la base principale et la base
  d'archive), et la classe entière de défauts qu'elle représente ;
- **Partie B** — rendre la gestion des rôles utilisable et sûre pour le superadmin (changer
  un rôle sans toucher au mot de passe, garde-fous d'escalade).

## 1. Modèle / effort

**Claude Opus 4.8, effort HAUT.** Deux raisons cumulées : c'est du **RBAC** (une erreur de
garde = escalade de privilèges), et c'est une **écriture bloquée en production** dont la cause
est indirecte (un déclencheur SQL invisible depuis le code applicatif). La suite de tests ne
peut PAS attraper ce défaut (voir §2.3) : la rigueur du raisonnement remplace ici le filet des
tests existants.

---

# PARTIE A — la dérive de type dans la base d'archive

## 2. Diagnostic

### 2.1 Ce qui est DÉJÀ vérifié (ne pas refaire)

- La table principale est **conforme au modèle**. `SHOW CREATE TABLE users` en production
  rend `` `role` varchar(50) NOT NULL `` avec
  `CONSTRAINT fk_users_role_roles_name FOREIGN KEY (role) REFERENCES roles (name) ON UPDATE CASCADE`.
  La migration `0021` a donc parfaitement appliqué sa conversion Enum → VARCHAR.
- Le modèle déclare bien `String(50)` + FK (`app/domain/models.py:96-101`).
- `'Manager'` **existe** dans la table `roles` : la route valide `role in known_role_names`
  avant d'écrire (`app/web/routes/users.py:72`), sinon le PO aurait eu un message d'erreur et
  non un 500. Ce n'est donc **ni** un problème de FK (qui rendrait l'erreur 1452), **ni** un
  problème de longueur (7 caractères dans un VARCHAR(50)).

### 2.2 L'hypothèse principale — À CONFIRMER AVANT TOUT CODE

L'erreur 1265 « Data truncated for column » est la **signature d'un ENUM** qui refuse une
valeur hors liste. Puisque la colonne principale n'est pas un ENUM, l'ENUM est **ailleurs sur
le chemin d'écriture** : dans la **base d'archive append-only**, atteinte par un **déclencheur
SQL** posé sur la table principale.

Mécanique en cause, dans `scripts/setup_archive_backup.py` :

- `_ensure_archive_table` (`:113`) crée `<table>_archive` avec
  `CREATE TABLE IF NOT EXISTS`, en **recopiant les types** de la principale (`_columns`, `:86`,
  lit `information_schema.columns.column_type`) — donc un ENUM de la principale devient un ENUM
  dans l'archive.
- Pour l'évolution de schéma, il ne gère que les colonnes **NOUVELLES** :
  `if name not in existing: ALTER TABLE ... ADD COLUMN` (`:138-143`).
  **Il ne compare jamais le TYPE d'une colonne déjà présente, et ne le corrige donc jamais.**
- `_ensure_triggers` (`:146`) pose `AFTER INSERT/UPDATE/DELETE` sur la principale, qui font
  `INSERT INTO <archive_db>.<table>_archive (...)`.

⇒ Si `users_archive.role` a été créée quand la principale portait encore
`enum('superadmin','admin','operateur')` (avant la migration `0021` du 21 juillet), elle est
**restée un ENUM**. Chaque `INSERT` dans `users` déclenche la copie vers l'archive, l'ENUM
refuse `'Manager'`, et l'erreur remonte sur l'`INSERT` d'origine — en nommant la colonne
`role`, ce qui donne l'illusion que la table principale est en cause.

**COMMANDES DE CONFIRMATION** (à faire jouer par le PO sur le NAS, ou à reproduire en
testcontainer) :

```
SHOW CREATE TABLE apsys_qr_archive.users_archive;
SHOW CREATE TABLE apsys_qr_archive.quality_control_rules_archive;
```

**RÈGLE D'ARRÊT** : si `users_archive.role` n'est **pas** un ENUM, l'hypothèse est fausse.
**Arrêtez-vous, ne construisez pas la Partie A**, et remontez le résultat en §10 avec votre
propre diagnostic. Ne « corrigez » pas au hasard une base de production.

### 2.3 Pourquoi ni les tests ni la validation au boot ne pouvaient l'attraper

À écrire dans la note de livraison, c'est l'enseignement du lot :

- **Les tests** construisent la base en rejouant les migrations depuis zéro : la conversion
  `0021` y a donc toujours lieu, et **aucun banc de test ne pose les déclencheurs d'archive**.
  La divergence est structurellement invisible aux tests actuels.
- **La validation au démarrage** ne compare que la révision Alembic et la **présence** des
  tables (`app/core/schema_validation.py:128` et `:142`) — jamais la forme des colonnes, et
  jamais la base d'archive. La base annonçait « 0024 = head », les tables existaient, le boot
  passait au vert.

### 2.4 Le second cas latent — À TRAITER DANS CE LOT

L'historique complet des migrations ne contient que **deux** changements de type de colonne
(tout le reste des `type_=` sont des suppressions de contraintes) :

| Migration | Colonne | Changement | Risque si l'archive est restée en arrière |
|---|---|---|---|
| `0021` | `users.role` | `enum(...)` → `varchar(50)` | **ACTIF** : c'est le bug du jour |
| `0020` | `quality_control_rules.procedure_pdf` | `BLOB` → `LONGBLOB` | **LATENT ET GRAVE** : un `blob` plafonne à 65 535 octets. Si l'archive est restée en `blob`, **enregistrer une procédure QC en PDF de plus de 64 Ko échoue ou se tronque** — or un PDF dépasse presque toujours 64 Ko |

⇒ La correction générique de §3 doit réparer **les deux**, et le test de §6 doit couvrir
explicitement le cas `BLOB → LONGBLOB` en plus du cas `ENUM → VARCHAR`.

## 3. Partie A — la correction

### 3.1 Réconcilier les types des colonnes existantes

Dans `_ensure_archive_table`, après la boucle d'ajout des colonnes nouvelles, ajouter une
**réconciliation des types**. Politique EXIGÉE, dans cet ordre :

1. **Jamais d'ENUM ni de SET dans l'archive.** À la création comme à la réconciliation, un
   `enum(...)` ou `set(...)` de la principale devient un **`VARCHAR(255)`** dans l'archive.
   Motif : l'archive est un **journal d'histoire**, elle ne doit rien valider ni contraindre —
   son rôle est d'accepter tout ce que la principale a accepté, y compris des valeurs devenues
   invalides depuis. Un ENUM y est une bombe à retardement à chaque évolution du vocabulaire.
2. **Jamais de rétrécissement.** Si le type de la principale est plus **étroit** que celui de
   l'archive (ex. `varchar(255)` → `varchar(50)`, ou `LONGBLOB` → `BLOB`), **ne touchez pas à
   l'archive** : la convertir tronquerait de l'histoire déjà enregistrée. Journalisez la
   divergence et laissez la colonne large.
3. **Sinon**, si le type diffère, `ALTER TABLE ... MODIFY COLUMN <col> <type_principal> NULL`.
4. **Toujours `NULL`** : les colonnes d'archive restent nullables (une ligne `DELETE` peut
   n'avoir qu'une partie des valeurs). C'est déjà la règle à la création (`:127`), ne la
   cassez pas en réconciliant.

Le comparateur de types doit être **tolérant aux formes équivalentes** (`int(11)` vs `int`,
casse, `unsigned`, collation dans le `column_type`) : une réconciliation qui « corrige » en
boucle des types déjà équivalents ferait un `ALTER` inutile sur des tables volumineuses à
chaque exécution. Le script doit être **idempotent** : deux exécutions de suite, la seconde ne
produit **aucun** `ALTER`. C'est un test exigé (§6).

### 3.2 Rendre compte, ne pas travailler en silence

Le script affiche déjà un bilan (« 37 tables + triggers »). Il doit désormais **nommer
explicitement** chaque colonne réconciliée (`table.colonne : <ancien> → <nouveau>`) et chaque
divergence **laissée en place** au titre de la règle 2. Un déploiement qui répare
silencieusement une base de production est un déploiement qu'on ne sait pas auditer.

### 3.3 Recréation des déclencheurs

Les déclencheurs sont déjà recréés à chaque exécution (`DROP TRIGGER IF EXISTS` puis `CREATE`,
`:154-157`) : rien à changer. Vérifiez seulement que la réconciliation a lieu **avant** la
recréation des déclencheurs dans l'ordre d'exécution de `main()`.

### 3.4 Aucune migration Alembic — et c'est délibéré

La base d'archive **n'est pas gouvernée par Alembic** : elle est dérivée de la principale par
ce script, qui en est la seule source de vérité. La réparation se fait donc en **rejouant
`archive-setup`** après déploiement (§9), pas par une migration ni par un `ALTER` à la main.

---

# PARTIE B — gestion des rôles par le superadmin

## 4. État des lieux vérifié

- `utilisateurs.gerer` **n'est accordée à aucun rôle au seed** : seul le superadmin l'a (par
  code). Ne changez pas cela.
- La page `/users` n'a **qu'un seul formulaire** (en haut) qui crée *ou* met à jour, et il
  **exige un mot de passe** (`app/web/routes/users.py:72`). Dans la liste, le rôle n'est
  qu'une **pastille de lecture** (`app/templates/users/index.html:83`).
  ⇒ Changer un rôle oblige aujourd'hui à réinitialiser le mot de passe de la personne.
- La route de réinitialisation refuse de toucher un superadmin (`users.py:113`), et le tableau
  masque l'action pour ces lignes (`index.html:88`).
- `users_save` ne refuse qu'un seul cas : rétrograder le **dernier** superadmin (`users.py:79-83`).

## 5. Partie B — le travail attendu

### 5.1 Une action dédiée « changer le rôle », sans mot de passe

Nouvelle route `POST /users/change-role`, permission `utilisateurs.gerer`, patron habituel
(`verify_csrf(request, form)` **avant** `require_web_user`, puis redirection PRG avec un
`msg`). Nouvelle méthode de repository `UserRepository.update_role(user_id, role) -> bool` —
et **surtout** :

> **Le changement de rôle DOIT incrémenter `session_version`.** C'est le mécanisme
> d'invalidation de session : `app/core/auth.py:31` déconnecte un utilisateur dont la version
> de session ne correspond plus. Sans cet incrément, **une rétrogradation ne prend effet
> qu'à la prochaine déconnexion** — la personne garde ses anciens droits en séance. Suivez le
> patron de `update_password` (`app/domain/repositories/user.py:71`).

Dans le tableau de `/users`, remplacer la pastille de rôle par une liste déroulante + un
bouton, dans un formulaire par ligne avec jeton CSRF. Conservez l'affichage en pastille pour
les lignes non modifiables (voir gardes ci-dessous).

### 5.2 Les quatre gardes

1. **Rôle inconnu refusé** : `role in {r.name for r in RoleRepository(db).all()}`, comme le
   fait déjà `users_save`.
2. **Jamais son propre rôle** : un utilisateur ne change pas son propre rôle, même superadmin
   — c'est la protection contre l'auto-enfermement. Message clair, pas un 403 muet.
3. **Le dernier superadmin n'est pas rétrogradable** : réutilisez la logique existante
   (`users.py:79-83` + `count_by_role`), ne la réécrivez pas. En revanche **rétrograder un
   superadmin est AUTORISÉ s'il en reste un autre** — c'est un besoin explicite du PO.
4. **Seul un superadmin peut ATTRIBUER le rôle superadmin.** Aujourd'hui rien ne l'interdit ;
   c'est sans conséquence tant que `utilisateurs.gerer` reste superadmin-only, mais le jour où
   cette permission est déléguée à un admin, celui-ci pourrait se promouvoir. Fermez-le
   maintenant, dans les deux routes (`/users/change-role` **et** `/users/save`).

### 5.3 Fermer le contournement du formulaire d'upsert

`users_save` appelle `UserRepository.upsert` (`app/domain/repositories/user.py:55`), qui
**écrase le mot de passe** d'un compte existant. Un acteur détenant `utilisateurs.gerer` peut
donc **reprendre un compte superadmin** en le « recréant » — alors que la route dédiée de
réinitialisation le lui interdit explicitement (`users.py:113`). Deux chemins, deux règles :
c'est une incohérence de sécurité.

⇒ `users_save` doit **refuser de modifier un compte superadmin existant** (message explicite,
pas un 500), et s'aligner ainsi sur la règle de `users_reset_password`. La création d'un
nouveau compte superadmin par un superadmin reste permise (§5.2 point 4).

### 5.4 Tracer

Le fichier journalise déjà les gestes sensibles en `warning` avec l'acteur et la cible
(`users.py:121` et `:160`). Faites de même pour un changement de rôle : acteur, cible, ancien
rôle, nouveau rôle. **Aucun mot de passe, aucun hachage** dans les journaux.

## 6. Tests (obligatoires, dans ce lot)

**Partie A** — nouveau `tests/test_archive_type_reconciliation.py`, en **`integration`**
(MariaDB testcontainers : ENUM, LONGBLOB et déclencheurs n'existent pas sous SQLite) :

- **Le cas du jour, reproduit de bout en bout** : créer la table d'archive alors que la
  principale porte un `enum(...)`, convertir la principale en `varchar(50)`, rejouer le script,
  puis **insérer une valeur hors de l'ancien ENUM dans la principale et vérifier que
  l'`INSERT` réussit** et que la ligne est bien arrivée dans l'archive. C'est le test qui
  prouve la correction ; un test qui se contente de comparer `information_schema` ne prouve pas
  que l'écriture passe.
- **Le cas latent `BLOB` → `LONGBLOB`** (§2.4) : écrire une valeur binaire de plus de 64 Ko et
  vérifier qu'elle traverse le déclencheur intacte (taille relue identique).
- **Jamais d'ENUM dans l'archive**, à la création comme après réconciliation.
- **Pas de rétrécissement** : principale `varchar(50)` / archive `varchar(255)` → l'archive
  reste en 255, et la divergence est signalée dans la sortie.
- **Idempotence** : deuxième exécution consécutive → **zéro `ALTER`** (comparez les types avant
  et après, et vérifiez que la sortie ne rapporte aucune réconciliation).
- **Colonne nouvelle** : le comportement existant (`ADD COLUMN`) ne régresse pas.

**Partie B** — nouveau `tests/test_users_change_role.py` (unitaire) :

- matrice CSRF absent / CSRF invalide / sans permission ;
- changement nominal : rôle en base ET **`session_version` incrémentée** (vérification
  explicite, c'est le point qu'on oublie) ;
- rôle inconnu refusé ; propre rôle refusé ; dernier superadmin non rétrogradable ;
  **superadmin rétrogradable s'il en reste un autre** ;
- un non-superadmin ne peut pas **attribuer** `superadmin` (les deux routes) ;
- `users_save` refuse de modifier un superadmin existant (§5.3), et le mot de passe de ce
  compte est **inchangé** après la tentative ;
- non-régression : la suite `tests/` existante sur les utilisateurs et les rôles.

**Grille d'exécution (règle de tous les briefs)** : ciblé pendant le développement →
`-m "unit and not slow"` avant chaque commit → **suite complète = UN SEUL `uv run pytest`
SANS `-m`, au premier plan, avant livraison**. Tout découpage est un écart à déclarer, et
impose de couvrir explicitement `-m concurrency`. La suite complète prend ~1 h 30 : c'est
normal, ne la découpez pas.

## 7. Versioning

Bump **1.39.0** dans les **4 fichiers** : `pyproject.toml`, `app/__init__.py`, `CHANGELOG.md`
(entrée en tête) et **`uv.lock`** — ne l'oubliez pas, c'est l'incident du lot C4bis. Vérifiez
avec `uv lock --check`.

## 8. Interdits / garde-fous

- **Aucune migration Alembic**, aucun `ALTER` manuel sur la base de production : la réparation
  passe par le script (§3.4).
- **N'élargissez pas les permissions par défaut** : `utilisateurs.gerer` reste hors des rôles
  système, `journal.consulter` aussi.
- **Aucun `commit` / `rollback` en couche présentation** — allowlist du garde-fou vide,
  elle doit le rester.
- **Ne touchez pas** aux routes SAV/RMA, aux étiquettes, ni à `app/web/routes/rma.py` : le lot
  S4 y travaille en parallèle.
- Aucun secret, aucune IP, aucun nom de base de production en dur dans le dépôt. Le nom de la
  base d'archive se lit dans l'environnement (`APSYS_ARCHIVE_DB_NAME`, défaut
  `<principale>_archive`), jamais écrit en clair.
- Pas de `docker stop` / `rm` par filtre global : le démon Docker est partagé entre sessions,
  Ryuk nettoie les conteneurs de test. Ne touchez que vos propres conteneurs, par identifiant
  exact.

## 9. Déploiement — à documenter dans la note de livraison

La correction n'a d'effet **qu'après avoir rejoué `archive-setup`** avec la nouvelle image.
Séquence à écrire noir sur blanc pour le PO, dans l'ordre :

1. sauvegarde ;
2. archive du dépôt, extraction sur le NAS ;
3. **build avec `--profile tools`** — sinon l'image `archive-setup` reste périmée et ne
   corrige rien, en silence (c'est exactement le piège vécu le 21 juillet) ;
4. `up -d` ;
5. **`archive-setup`**, et **relire sa sortie** : elle doit nommer les colonnes réconciliées ;
6. recette : créer un compte avec le rôle `Manager` — c'est le geste qui a échoué.

## 10. Note de livraison (à remplir par l'exécuteur)

Obligatoire : le **résultat des commandes de confirmation** de §2.2 (et, si l'hypothèse est
fausse, votre diagnostic à la place du code — cf. règle d'arrêt) ; la politique de
réconciliation réellement implémentée avec ses numéros de ligne ; la liste des colonnes que la
règle 2 laisse volontairement divergentes ; comment chacune des quatre gardes de §5.2 est
tenue ; **tous** les écarts et décisions, même ceux qui vous semblent évidents ; les preuves
(suite complète en un seul run, ciblés, `ruff`, `uv lock --check`) ; et la séquence de
déploiement de §9.

---

## 10bis. NOTE DE LIVRAISON

Version livrée **1.39.0**. Branche `fix/roles-archive-drift`, base `60404ba` (= `main`
= v1.37.0). **Aucune migration Alembic** (conforme §3.4 : l'archive n'est pas gouvernée
par Alembic).

### 10.1 Règle d'arrêt du §2.2 — hypothèse CONFIRMÉE, deux fois

**a) Reproduction en testcontainer**, faite AVANT d'écrire la moindre ligne de correctif
(MariaDB 11.4.12, `sql_mode` = `STRICT_TRANS_TABLES,…`). Scénario : table principale avec
`role ENUM('superadmin','admin','operateur')` → table d'archive créée par la logique
d'AVANT (types recopiés verbatim) → `ALTER` de la seule principale en `VARCHAR(50)`
(= migration `0021`) → `INSERT` d'un rôle sur mesure :

```
users.role         : varchar(50)          <- principale CONFORME
users_archive.role : enum('superadmin','admin','operateur')   <- archive restée en arrière
INSERT ... VALUES ('po','Manager')
  -> DataError: (1265, "Data truncated for column 'role' at row 1")
```

C'est **l'erreur de production au caractère près**, y compris le fait qu'elle nomme la
colonne `role` et donne l'illusion que la principale est en cause.

**b) Confirmations production transmises par le PO** (les deux `SHOW CREATE TABLE`
demandés) :

| Colonne | Principale | Archive | Verdict |
|---|---|---|---|
| `users.role` | `varchar(50)` | `enum('superadmin','admin','operateur')` | **CONFIRMÉ — cause du 500** |
| `quality_control_rules.procedure_pdf` | `longblob` | `blob` | **CONFIRMÉ ARMÉ** |

⚠️ **Le second cas n'est donc pas « latent » mais ARMÉ en production** : un `blob` plafonne
à 65 535 octets, et une procédure QC en PDF dépasse presque toujours 64 Ko. Aujourd'hui,
sur le NAS, enregistrer une telle procédure échoue (ou tronque). Ce lot le répare, et le
§6 le couvre par un test dédié (charge de 200 Ko relue à l'octet près).

### 10.2 Politique de réconciliation réellement implémentée

Tout est dans `scripts/setup_archive_backup.py`, dans l'ordre exigé par le §3.1 :

| Règle | Implémentation | Lignes |
|---|---|---|
| 1 — jamais d'ENUM/SET | `_archive_type()` : `enum(...)`/`set(...)` → `varchar(255)`. Appliqué **à la création** (`col_defs`, l. 245), **à l'ajout de colonne** (l. 277) et **à la réconciliation** (l. 272) | `_archive_type` l. 161-170 |
| 2 — jamais de rétrécissement | `_would_shrink()` : compare deux **capacités** ; si le type visé est plus étroit, la colonne est laissée large et la divergence journalisée (`keep`) | `_capacity` l. 190-221, `_would_shrink` l. 223-229, branche l. 285-290 |
| 3 — sinon `MODIFY COLUMN` | `ALTER TABLE … MODIFY COLUMN <col> <type_principal> NULL` | l. 293-300 |
| 4 — toujours `NULL` | Le `NULL` est dans le `MODIFY` (l. 297) comme dans le `CREATE` (l. 245) et le `ADD COLUMN` (l. 277) | — |

**Le comparateur** (`_normalized_type`, l. 173-187) tolère : la casse, les espaces
multiples, la **largeur d'affichage des entiers** (`int(11)` ≡ `int` — MariaDB la rend,
MySQL 8 non), `integer` ≡ `int`, et un `character set` / `collate` accolé au type.
**Idempotence prouvée** par un test dédié sur une table mêlant `int(11)`,
`bigint unsigned`, `enum`, `varchar`, `longblob`, `datetime(6)` et `decimal(10,2)` :
seconde exécution ⇒ **zéro `ALTER`**, types identiques avant/après, et la sortie affiche
« Types réconciliés : aucun ».

**La capacité** (`_capacity`) est un **ordre conservateur**, pas un compte d'octets exact :
une seule échelle pour tous les types (`blob` 65 535, `longblob` 4 294 967 295,
`varchar(n)` → n, `int` → 11, `bigint` → 20, `enum`/`set` → longueur de la plus longue
valeur du vocabulaire). Elle ne sert qu'à répondre à **une** question : « ce changement
peut-il tronquer de l'histoire déjà écrite ? ». Une seule échelle permet de bloquer aussi
les changements **de famille** dangereux (archive `varchar(255)` → principale `int` serait
un rétrécissement et est refusé), tout en autorisant les inoffensifs (`int` →
`varchar(50)`).

**Limite connue et assumée** : `_capacity` retourne `None` (donc « non comparable », donc
`ALTER` appliqué) pour les types dont je ne sais pas ordonner la capacité — dates,
`float`/`double`, et **`decimal(p,s)`** notamment. Un hypothétique `decimal(10,2)` →
`decimal(5,2)` passerait donc sans garde-fou. Aucun cas de ce genre n'existe dans
l'historique des migrations (les deux seuls changements de type sont ceux du §2.4), et le
compte-rendu de §3.2 rend le geste visible. À rouvrir si une migration future touche un
décimal.

### 10.3 Colonnes laissées volontairement divergentes (règle 2)

**Aucune, sur le schéma de production actuel.** Les deux seules dérives réelles
(`users.role`, `quality_control_rules.procedure_pdf`) sont des **élargissements** : elles
seront toutes deux réconciliées. La règle 2 est un garde-fou pour l'avenir, pas une
exception d'aujourd'hui — elle est néanmoins couverte par un test (principale
`varchar(50)` / archive `varchar(255)` contenant déjà une valeur de 200 caractères :
l'archive reste en 255, la valeur survit, la divergence est nommée en sortie).

**Une exception délibérée, à connaître** : la colonne de service `_archive_op` de chaque
table d'archive reste un `ENUM('INSERT','UPDATE','DELETE')`. Elle n'est pas dérivée de la
principale — son vocabulaire est figé par le script lui-même, pas par le métier, donc elle
ne peut pas dériver. La réconciliation ne parcourt que les colonnes de la principale et ne
la touche jamais.

### 10.4 Comment chaque garde est tenue

`app/web/routes/users.py`, route `users_change_role` (l. 102-164) :

| Garde §5.2 | Tenue par | Ligne |
|---|---|---|
| 1 — rôle inconnu refusé | `new_role not in {r.name for r in RoleRepository(db).all()}` | l. 124-125 |
| 2 — jamais son propre rôle | `target.id == user.id` → message clair, pas de 403 muet | l. 130-133 |
| 3 — dernier superadmin non rétrogradable | logique existante **réutilisée** (`count_by_role`), pas réécrite ; rétrograder un superadmin **non-dernier reste autorisé** | l. 134-142 |
| 4 — seul un superadmin ATTRIBUE `superadmin` | fermé sur les **deux** routes : `users_change_role` l. 150-152, `users_save` l. 78-82 | — |

`session_version` est incrémentée dans `UserRepository.update_role`
(`app/domain/repositories/user.py` l. 66-82), sur le patron exact de `update_password`.
Vérifié **deux fois** dans les tests : par l'incrément en base, et fonctionnellement — un
compte connecté rétrogradé **perd l'accès sans se déconnecter**.

§5.3 (contournement de l'upsert) : `users_save` refuse désormais **tout compte superadmin
existant** (l. 84-99), en s'alignant sur `users_reset_password` (l. 190). Test dédié : après
la tentative, le rôle ET le **hachage de mot de passe** du superadmin visé sont inchangés.

§5.4 : journal `warning` `role_changed actor=… target=… (id=…) from=… to=…` (l. 159-163).
Un test vérifie que le hachage du mot de passe de la cible **n'apparaît pas** dans la ligne.

### 10.5 Écarts et décisions — TOUS, y compris les évidents

1. **AJOUT d'une 5e garde (« 4bis ») — ✅ CONSERVÉE, décision PO du 2026-07-26.**
   `users_change_role` refuse qu'un **non-superadmin modifie le rôle d'un superadmin**
   (l. 143-149). Le brief ne la demande pas. Motif : le §5.3 fait refuser à `users_save`
   toute modification d'un superadmin existant ; sans cette garde, le même acteur
   non-superadmin obtiendrait par `/users/change-role` ce que `/users/save` vient de lui
   refuser — exactement l'incohérence « deux chemins, deux règles » que le §5.3 corrige.
   Sans conséquence aujourd'hui (`utilisateurs.gerer` est superadmin-only), décisive le
   jour où la permission est déléguée. **Elle ne restreint pas le besoin PO** : un
   superadmin rétrograde toujours un autre superadmin non-dernier. **Le PO a tranché : on la
   garde** — elle reste retirable en une condition + un test si l'avis change.

2. **Ordre des gardes.** La garde 3 (anti-lockout) est évaluée **avant** les gardes
   d'habilitation, pour que l'opérateur lise le message le plus informatif
   (« dernier superadmin » plutôt que « pas les droits »). Sans cet ordre, la garde 3
   serait inatteignable — donc intestable — puisque la 4bis la précéderait dans tous les
   cas où elle pourrait jouer. Aucun effet sur ce qui est autorisé : seul le message change.

3. **Test existant modifié** : `tests/test_roles_admin_ui.py::test_second_superadmin_can_be_demoted`
   passait par `/users/save`, que le §5.3 ferme. Le **besoin métier vérifié est
   identique** (rétrograder un superadmin quand il en reste un autre) ; le test emprunte
   désormais la route dédiée, ET vérifie en plus que l'ancien chemin est bien refusé sans
   effet. Aucun test supprimé ni affaibli dans tout le lot.

4. **`/users/save` : l'ancienne garde « dernier superadmin » a disparu** — elle est
   devenue inatteignable, le refus de tout superadmin existant la précédant et la couvrant
   strictement. Le comportement observable est inchangé (le rôle n'est pas modifié) ; seul
   le message diffère. `test_last_superadmin_cannot_be_demoted` passe sans modification.

5. **Interface** : la pastille de rôle devient un sélecteur + bouton par ligne
   (`app/templates/users/index.html`). Elle **reste une pastille de lecture** sur les
   lignes que les gardes refuseraient de toute façon (sa propre ligne, le dernier
   superadmin, un superadmin vu par un non-superadmin) — pas de bouton qui échoue.
   L'option `superadmin` est masquée aux non-superadmins dans les **deux** sélecteurs
   (création et liste) ; ce n'est qu'un miroir de l'interface, les routes restent seules
   juges.

6. **CSS** : ajout de `.users-role-form` dans `app/static/css/pages/settings.css` et
   **bump du cache-buster** de `users/index.html` en `?v=2.0.3` (il était en `2.0.1`).
   Sans ce bump, le navigateur d'un utilisateur existant servirait l'ancienne feuille et
   le sélecteur s'afficherait non stylé — piège déjà rencontré sur ce projet.

7. **Recette visuelle FAITE, sans MySQL** (cf. §10.5ter) : la page `/users` a été rendue
   telle que le serveur la produit, puis inspectée en DOM et en **styles calculés** à
   **1280 px et 375 px** — même méthode que la revue du fix UI portail. La recette
   *fonctionnelle* sur la vraie base reste au PO au déploiement.

8. **`ruff` : 4 erreurs préexistantes**, toutes dans `docs/build_*.py`
   (`F841`, `E741`, 2 × `F401`) — fichiers **non touchés** par ce lot, non corrigés ici
   (hors périmètre). Les fichiers du lot passent `ruff` sans aucune remarque.

9. **Signature interne modifiée** : `_archive_columns` (noms seuls) devient
   `_archive_column_types` (nom → type) — la réconciliation a besoin des types. Fonction
   privée, aucun appelant hors du script.

10. **Test d'intégration : conteneur MariaDB dédié au module.** Le script d'archive est
    une étape **privilégiée** (`CREATE DATABASE`, DDL sur deux bases, `CREATE TRIGGER`) :
    le compte applicatif de la fixture partagée `mariadb_engine` n'a pas ces droits. Le
    module démarre donc son propre conteneur (via `start_mariadb_container`, même
    stratégie d'attente) et s'y connecte en `root`. Coût : un démarrage de conteneur
    supplémentaire (~20 s). Chaque test crée son **propre couple de bases** (suffixe
    aléatoire) et le détruit : aucun état partagé, aucun conteneur d'autrui touché,
    conforme au §8.

11bis. **Alembic éteint les loggers applicatifs pour toute la session de tests — piège
    déjà connu du dépôt, re-rencontré ici.** Mon test de journalisation était **vert
    isolément, rouge en suite complète** (zéro enregistrement). Cause réelle, vérifiée
    directement et non supposée :

    ```
    fileConfig('alembic.ini')  ->  logging.getLogger('app.web.routes.users').disabled : False -> True
    ```

    `alembic/env.py:21` appelle `fileConfig`, dont `disable_existing_loggers` vaut **True
    par défaut** : tout test qui joue une migration désactive, pour le RESTE de la session,
    chaque logger déjà créé à l'import. Mon fichier de test passe après eux dans l'ordre
    alphabétique. C'est **exactement** le piège documenté dans
    `tests/test_permission_resolver.py:53-60`, qui applique déjà le même correctif
    (`logger.disabled = False`). En production l'application ne passe jamais par le
    `fileConfig` d'Alembic. Le test réactive donc le logger, et pose en outre son handler
    **sur le logger visé** plutôt que via `caplog` (qui dépend, lui, des handlers de la
    racine). Assertion inchangée. **Piste de fond, hors périmètre** : passer
    `disable_existing_loggers=False` dans `alembic/env.py` supprimerait la classe entière
    de faux négatifs, au lieu de la contourner test par test.

11ter. **Ma première assertion était trop faible — corrigé.** Le test se contentait de
    `status_code == 303`, or **un refus de garde renvoie AUSSI 303** : un refus silencieux
    aurait donc pu passer pour un succès, et l'absence de ligne de journal être imputée à
    tort au mécanisme de capture (c'est la mauvaise piste que j'ai d'abord suivie). Le test
    vérifie désormais **l'effet en base** (`role == "admin"`) en plus de la ligne de
    journal. Les autres tests du fichier ne souffraient pas de ce défaut : ils vérifient
    tous l'état en base après la redirection.

11. **Marqueur `integration` explicite** sur `tests/test_archive_type_reconciliation.py` :
    le hook `pytest_collection_modifyitems` classe par les fixtures MariaDB « racines »,
    qu'un module à conteneur propre n'utilise pas — sans `pytestmark`, ces tests auraient
    été comptés comme `unit` et lancés dans la boucle de dev rapide.

### 10.5bis Trouvailles de ma relecture, APRÈS le premier commit

12. **⚠️ UN TROISIÈME CAS EXISTE, ET IL CONCERNE LA MISSION SAV EN COURS.**
    `demandes_sav.statut` est **encore un `ENUM`** dans la principale
    (`app/domain/models.py:537` : `Enum("nouvelle","en_cours","terminee","annulee")`).
    Aujourd'hui l'archive en porte la copie conforme : **rien ne casse**. Mais le jour où un
    lot SAV ajoute un statut à ce vocabulaire, la migration change la principale, l'archive
    garde l'ancien ENUM, et **la première écriture du nouveau statut bloque en production** —
    exactement le défaut du jour, sur une table que les lots S5 à S8 sont en train de faire
    évoluer. Après ce correctif + `archive-setup` rejoué, cette colonne d'archive devient
    `varchar(255)` et le piège est **désamorcé pour de bon**. C'est l'argument le plus fort
    pour déployer ce lot avant la suite du SAV, et non après.

13. **Correction d'une faille de ma propre règle 2 (capacité d'un `SET`).** `_capacity`
    retournait la longueur du plus long membre pour un `SET` comme pour un `ENUM`. C'est
    juste pour un ENUM (une seule valeur stockée), **faux pour un SET** : celui-ci stocke une
    COMBINAISON de membres séparés par des virgules, donc sa capacité est la **somme**. Une
    archive en `set('x','y')` (capacité réelle 3, estimée 1) face à une principale
    `varchar(2)` aurait été convertie — et « x,y » tronqué. Corrigé : somme des membres +
    les séparateurs. **Aucun `SET` n'existe aujourd'hui dans le schéma** : trou théorique,
    corrigé par principe, puisque tout l'objet de ce lot est de traiter une *classe* de
    défauts plutôt qu'un cas.

14. **Références de ligne de cette note recalées** après les derniers remaniements : elles
    avaient glissé de 1 à 3 lignes sur les tableaux de §10.2 et §10.4. Vérifiées une à une.

15. **Resynchronisation sur `main` = `077722b` (v1.38.0, S4 mergé)** : la branche était basée
    sur `60404ba`. `main` fusionné dans la branche (pas de réécriture d'historique, la
    branche était déjà poussée et potentiellement en cours de revue). **La numérotation
    1.39.0 est confirmée** — S4 a bien pris 1.38.0, aucun renumérotage nécessaire.

### 10.5ter Recette visuelle de `/users` (décision PO : « fais comme tu dis »)

Pas de MySQL sur ce poste, donc pas de serveur applicatif à piloter. La page a été **rendue
telle que le serveur la produit** (client de test, SQLite en mémoire, feuilles de style
servies par `/static` puis inlinées), servie en HTTP et inspectée en **DOM + styles
calculés** à **1280 px et 375 px**.

**Résultats, 5 comptes en scène** (`stephane` = acteur superadmin, `secours` = 2e
superadmin, `atelier` = admin, `nicolas` = opérateur, `celine` = rôle sur mesure `Manager`) :

| Vérification | Résultat |
|---|---|
| Sélecteur présent sur les lignes modifiables | 4 lignes sur 5 |
| Ligne de l'acteur (`stephane`) | **pastille de lecture**, aucun sélecteur (garde 2) |
| `secours` (2e superadmin) | sélecteur actif ⇒ **rétrogradable**, conforme au besoin PO |
| Rôle présélectionné = rôle réel de la ligne | oui pour les 4 (Manager / admin / operateur / superadmin) |
| Jeton CSRF + `user_id` dans chaque formulaire | oui |
| 1280 px | sélecteur et bouton sur la même ligne, centres alignés, contenu dans la cellule |
| 375 px | empilement vertical, sélecteur et bouton à largeur égale (105 px) |
| Débordement horizontal de la page | **aucun**, aux deux largeurs ; le tableau défile dans son propre cadre |

16. **Défaut trouvé — dans mon harnais, pas dans le produit.** Au premier rendu, tous les
    sélecteurs ne proposaient qu'**une seule** option (`Manager`). Cause : le seed des rôles
    système vit dans la migration `0021` (et, sous pytest, dans l'écouteur `after_create` de
    `tests/conftest.py`) — aucun des deux ne tourne dans un script autonome, la table `roles`
    ne contenait donc que le rôle sur mesure. Harnais corrigé (même seed que la migration),
    rendu re-vérifié. **À retenir : un rendu hors pytest n'a pas les rôles système**, et un
    tel écran serait indéchiffrable si on le prenait pour la réalité.

17. **CSS mort supprimé, trouvé par les styles calculés.** Ma règle `.users-role-form select`
    (spécificité 0-1-1) déclarait hauteur, padding, bordure, fond et couleur — **toutes
    inertes** : le gabarit de champ de l'intranet
    (`body:not(.login-page):not(.public-product-page) select`, spécificité **0-3-1**,
    `min-height: 48px`) l'emporte. Les déclarations ont été retirées, ne laissant que la
    mise en page (flex, gap, empilement responsive), qui, elle, s'applique. **Rendu
    strictement identique avant/après** aux deux largeurs (48 px de hauteur, 14 px de
    padding, même bordure) — la preuve que le code retiré ne servait à rien. Le sélecteur
    adopte donc la hauteur standard des champs de l'application, comme les `select` déjà
    présents dans les tableaux (`.pg-table select` subit exactement le même arbitrage).
    Changement **CSS pur** : la suite complète n'a pas été rejouée pour lui, seuls les
    137 tests utilisateurs/rôles/RBAC l'ont été (verts) — aucun test n'observe le CSS.

### 10.6 Preuves

| Preuve | Résultat |
|---|---|
| Reproduction de l'incident (avant correctif) | `1265 Data truncated for column 'role'` — cf. §10.1 |
| `pytest tests/test_archive_type_reconciliation.py` | **7 / 7** (2 min 35, conteneur compris) |
| `pytest tests/test_users_change_role.py` | **21 / 21** |
| `pytest tests/test_roles_admin_ui.py tests/test_rbac_non_regression_matrix.py tests/test_users_change_role.py` | **137 / 137** |
| `pytest tests/test_alembic_no_drift.py tests/test_users_change_role.py` (contexte « logger éteint » reconstitué) | **22 / 22** |
| `ruff check tests/ app/ scripts/` | `All checks passed!` |
| `ruff check .` | 4 erreurs **préexistantes** dans `docs/build_*.py` (écart 8) |
| `uv lock --check` | OK, `apsys-qr-intranet 1.37.0 -> 1.39.0` |
| **Suite complète APRÈS fusion de `main` (S4), UN SEUL `uv run pytest` SANS `-m`** | **1849 / 1849, 0 échec, 0 erreur** (1 h 49 min 02 s) |

**C'est cette dernière passe qui fait foi** : elle est jouée sur la branche resynchronisée
sur `main` = `077722b` (v1.38.0), donc sur le code réellement proposé au merge. Le compte
1849 = 1821 (`main`, S4 compris) + 28 tests de ce lot — aucun test perdu au passage de la
fusion.

**Sur la suite complète — quatre passes, à déclarer honnêtement.** Une passe verte à
1806/1806 avant la fusion de `main` ; et avant elle, deux passes à **1805/1806**, sur le
même test de journalisation (écarts 11bis et 11ter) : défaut de **mon test**, jamais du code
livré. Ce défaut était **invisible** en ciblé comme en
`-m "unit and not slow"` — il ne se manifestait qu'après un test de migration Alembic dans
la même session. C'est l'illustration exacte de la règle du §6 : la suite complète en un
seul run n'est pas une formalité.

**Mode d'exécution — écart de forme à déclarer.** Le §6 demande la suite complète « au
premier plan ». Elle a bien été lancée en **un seul processus `uv run pytest`, sans aucun
`-m`, sans découpage** — mais en tâche de fond, l'outillage de cette session plafonnant une
commande au premier plan à 10 minutes, contre 1 h 36 pour la suite. La substance de la
règle (un seul run, aucun filtre, aucun assemblage de résultats partiels) est tenue ; la
sortie brute intégrale est conservée. Aucune couverture `-m concurrency` séparée n'est donc
nécessaire : ces tests sont dans le run.

### 10.7 Séquence de déploiement (§9) — à jouer par le PO

La correction **n'a aucun effet tant que `archive-setup` n'a pas été rejoué** avec l'image
reconstruite. Dans cet ordre, sans en sauter aucune :

1. **Sauvegarde** de la base (et vérifier qu'elle est lisible avant d'aller plus loin).
2. Archive du dépôt, extraction sur le NAS.
3. **`docker compose --profile tools build`** — **le `--profile tools` n'est pas
   optionnel** : sans lui l'image `archive-setup` n'est pas reconstruite, reste périmée,
   et le script corrigé n'est jamais exécuté. Rien n'échoue, rien ne prévient : c'est
   exactement le piège vécu le 21 juillet.
4. `docker compose up -d`.
5. **`docker compose --profile tools run --rm archive-setup`**, puis **relire sa sortie**.
   Elle doit nommer explicitement les colonnes réconciliées ; attendu sur le NAS :
   ```
     ~ users_archive.role : enum('superadmin','admin','operateur') -> varchar(50)
     ~ quality_control_rules_archive.procedure_pdf : blob -> longblob
     ~ demandes_sav_archive.statut : enum('nouvelle','en_cours','terminee','annulee') -> varchar(255)
   ```
   **Les deux premières sont certaines** (confirmées par vos `SHOW CREATE TABLE`). La
   troisième n'apparaîtra que **si `demandes_sav_archive` existe déjà** sur le NAS,
   c'est-à-dire si `archive-setup` a été rejoué depuis la livraison du SAV S1 ; si la table
   d'archive n'existe pas encore, elle sera simplement **créée** à cette occasion, déjà en
   `varchar(255)` (règle 1) — donc pas de ligne « réconciliée » pour elle. Les deux cas sont
   corrects ; ne vous inquiétez pas de son absence.
   Si en revanche la sortie annonce « aucun » **type réconcilié du tout**, **le build n'a
   pas pris** (retour à l'étape 3).
6. **Recette, le geste qui a échoué** : créer un compte avec le rôle `Manager` — et,
   tant qu'à faire, **enregistrer une procédure QC en PDF de plus de 64 Ko** (second cas,
   armé lui aussi).
7. Recette d'interface : sur `/users`, changer le rôle d'un compte **sans saisir de mot de
   passe** ; vérifier que la personne visée est bien déconnectée de sa session en cours.

**Zéro migration** : pas de `migrate upgrade` dans cette séquence.
