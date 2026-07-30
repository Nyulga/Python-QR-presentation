# Modèle de privilèges SQL — Innled QR

Séparation des comptes MariaDB par responsabilité. Aucun compte applicatif ne
détient de droit DDL : le schéma n'évolue que par le compte de migration, lancé
explicitement (service `migrate` / `mirror-migrate`).

## Comptes

| Compte | Usage | Base(s) | Droits |
|---|---|---|---|
| `apsys_qr_app` | Application intranet (`apsys-qr`) | principale | `SELECT, INSERT, UPDATE, DELETE` — **aucun DDL** |
| `apsys_qr_migrator` | Service `migrate` | principale | DDL complet (`CREATE, ALTER, DROP, INDEX, REFERENCES`) + DML |
| `apsys_qr_mirror_writer` | Synchro intranet → miroir + service `mirror-migrate` | miroir | DDL + DML sur la base miroir uniquement |
| `apsys_qr_public_reader` | Application publique (`apsys-qr-public`) | miroir | `SELECT` uniquement |
| `apsys_qr_archive_admin` | Services `archive-setup` / `archive-restore` | principale + archive + restore | `SELECT, TRIGGER` sur `apsys_qr` ; `SELECT, INSERT, CREATE, ALTER, INDEX` sur `apsys_qr_archive` ; droits de restauration sur `apsys_qr_restored` |
| `apsys_qr_backup` | Service `apsys-backup` (dump SQL quotidien) | principale + archive + miroir + portail + legacy | `SELECT` sur les cinq bases — **aucun DDL, aucune écriture** |
| `apsys_portal_public` | Application publique (`apsys-qr-public`) — portail client | portail | Moindre privilège **par table** : `SELECT` organisations/droits ; `SELECT, UPDATE` comptes ; `SELECT, INSERT, UPDATE, DELETE` sessions ; `INSERT` seul sur l'audit ; **`SELECT, INSERT` sur `portal_sav_requests` et `INSERT` seul sur `portal_sav_request_photos`** (canal SAV client, lot S8) ; `SELECT` sur `alembic_version` (validation de schéma au boot) — **aucun DDL, aucun accès principale/miroir** |
| `apsys_portal_admin` | Intranet (`apsys-qr`) — section « Accès clients » (superadmin) + **relève des demandes SAV client** (lot S8) | portail | `SELECT, INSERT, UPDATE, DELETE` sur la base portail — **aucun DDL** |
| `apsys_portal_migrator` | Service `portal-migrate` | portail | DDL complet + DML sur la base portail uniquement (identifiants via `.env.portal-migrate`) |
| `apsys_legacy_app` | Intranet (`apsys-qr`) — import + consultation Legacy (mission « import/export ») | legacy | `SELECT, INSERT, UPDATE, DELETE` sur la base Legacy — **aucun DDL**. INTRANET UNIQUEMENT : l'application publique n'y accède jamais, un seul compte applicatif suffit |
| `apsys_legacy_migrator` | Service `legacy-migrate` | legacy | DDL complet + DML sur la base Legacy uniquement (identifiants via `.env.legacy-migrate`) |

> L'**archive append-only** (`apsys_qr_archive`) est le backup total de la
> principale. Le compte applicatif n'y a **aucun droit** : seuls les triggers
> (definer = `apsys_qr_archive_admin`) y écrivent. Détails :
> `docs/database/ARCHIVE_BACKUP.md`.

### Règles

1. L'application intranet (`apsys_qr_app`) **ne peut pas** modifier le schéma :
   si une migration manque, elle est détectée par le validateur read-only
   (`app/core/schema_validation.py`) et l'app refuse de démarrer.
2. Le compte public (`apsys_qr_public_reader`) **n'a aucun accès** à la base
   principale, et seulement `SELECT` sur les tables miroir.
3. Le compte miroir (`apsys_qr_mirror_writer`) **n'a aucun accès** à la base
   principale.
4. Les mots de passe ne sont jamais en clair dans Git : injectés au
   provisionnement via variables d'environnement / secrets.
5. **Auto-grant MariaDB** : l'image officielle accorde `ALL PRIVILEGES` à
   `MYSQL_USER` (= `apsys_qr_app`) sur `MYSQL_DATABASE` au 1er démarrage du
   conteneur `db`. Le provisionnement **révoque** ce grant pour le compte
   applicatif avant de poser les seuls droits DML — sinon `apsys_qr_app` aurait
   du DDL, contournant le moindre privilège (cf. `01_create_accounts.sql.example`,
   étape 1).
6. **Portail client** (base `apsys_qr_portal`, mission « espace client ») :
   aucun compte portail n'a de droit sur la base principale ni le miroir, et
   réciproquement. Le compte public portail ne peut PAS créer de compte client
   ni toucher aux droits d'accès (`portal_asset_access` en lecture seule) : ces
   écritures passent exclusivement par l'intranet (`apsys_portal_admin`).
   L'audit portail est append-only côté public (`INSERT` sans `SELECT`).
   **Canal SAV client (lot S8)** : la base portail sert de BOÎTE AUX LETTRES —
   le public y DÉPOSE une demande (`INSERT` sur `portal_sav_requests`, plus
   `SELECT` pour compter son quota quotidien) et ses photos (`INSERT` seul :
   il ne relit jamais ce qu'il a déposé, décision PO P-2). La RELÈVE vers
   `demandes_sav` (base principale) et le marquage `collected` sont faits par
   l'**intranet** avec `apsys_portal_admin` : aucune requête ne va du public
   vers l'intranet, et le public ne reçoit AUCUN droit sur la base principale.
7. **Angle mort des grants par table** : pour un compte dont TOUS les droits
   sont posés table par table (à ce jour, seul `apsys_portal_public` —
   les autres comptes ont des grants par base, non concernés), MariaDB masque
   dans `information_schema.tables` toute table sur laquelle le compte n'a
   aucun privilège. Le validateur de schéma au boot
   (`app/core/schema_validation.py`) interroge `information_schema` pour
   trouver `alembic_version` : sans `GRANT SELECT` explicite sur cette table,
   il conclut à tort « Base non migrée » et l'application refuse de démarrer
   (constaté en production le 2026-07-21). Tout futur compte à droits par
   table utilisé par une application qui valide son schéma au boot doit donc
   recevoir `SELECT` sur `alembic_version`. Corollaire : un grant par table
   exige que la table existe (ERROR 1146) — le bloc §7b du provisionnement ne
   peut être joué qu'après `portal-migrate upgrade`.
8. **Base Legacy** (`apsys_qr_legacy`, mission « import/export produits ») :
   aucun compte Legacy n'a de droit sur la base principale, le miroir ou le
   portail, et réciproquement — seule passerelle applicative : le signalement
   d'erreur sur une ligne Legacy écrit dans `user_bug_reports` (base
   principale, compte `apsys_qr_app` standard), jamais l'inverse. INTRANET
   UNIQUEMENT : contrairement au portail, l'application publique ne lit ni
   n'écrit jamais cette base, d'où un seul compte applicatif
   (`apsys_legacy_app`, pas de distinction public/admin).

## Provisionnement

Template SQL : [`database/provisioning/01_create_accounts.sql.example`](../../database/provisioning/01_create_accounts.sql.example).

Appliquer une fois, sur une instance neuve, en remplaçant les mots de passe par
des valeurs fortes (ou en les injectant) :

```bash
# Exemple (adapter l'injection des mots de passe à votre orchestration) :
mariadb -u root -p < database/provisioning/01_create_accounts.sql
```

> ⚠️ Le mapping `.env` (`APSYS_DB_USER`, `APSYS_MIRROR_DB_USER`, etc.) doit
> correspondre à ces comptes. Voir `.env.production.example`,
> `.env.migrate.example` (compte `apsys_qr_migrator`, lu seulement par le service
> `migrate` via `env_file: [.env, .env.migrate]`) et `.env.public.production.example`.

## État actuel (transition)

À ce jour, le `.env` de banc local utilise un compte unique (`apsys_qr`). La
séparation ci-dessus est le **modèle cible de production neuve**. La bascule se
fait au provisionnement de la nouvelle instance ; aucune donnée historique n'est
reprise.
