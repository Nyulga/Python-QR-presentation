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
