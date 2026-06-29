# Base d'ARCHIVE append-only — backup total de la base principale

Sauvegarde **complète et sans perte** de la base principale, **inaccessible
depuis l'application**, dans laquelle **rien n'est jamais effacé** — même une
ligne supprimée de la principale y est conservée.

```
App (compte apsys_qr_app — AUCUN droit sur l'archive)
   │ INSERT / UPDATE / DELETE
   ▼
BASE PRINCIPALE (apsys_qr) ──triggers AFTER (definer privilégié)──▶ apsys_qr_archive
       │                                                            (append-only)
       └── sync filtrée ──▶ MIROIR PUBLIC (apsys_qr_mirror, partiel, séparé)
```

À ne pas confondre avec le **miroir public** (`apsys_qr_mirror`) qui est une copie
**partielle et filtrée** pour le site public. L'archive est une copie **totale**
destinée à la **restauration**.

## Comment ça marche

Pour chaque table de la principale, le provisionnement crée :

- une table `apsys_qr_archive.<table>_archive` : toutes les colonnes d'origine
  (sans contrainte), plus `_archive_id` (PK auto), `_archive_op`
  (`INSERT`/`UPDATE`/`DELETE`) et `_archive_at` (horodatage microseconde) ;
- 3 triggers `AFTER INSERT / UPDATE / DELETE` sur la table principale qui
  **insèrent** dans l'archive la ligne concernée (valeurs `NEW` pour
  insert/update, `OLD` pour delete).

Append-only : les triggers ne font que des `INSERT`. Aucune mise à jour ni
suppression dans l'archive → l'historique complet de chaque ligne est conservé,
y compris sa dernière valeur avant suppression.

## Isolation vis-à-vis de l'application

Les triggers s'exécutent avec les privilèges de leur **DEFINER** (le compte
privilégié qui lance le provisionnement), pas ceux de l'application. Le compte
applicatif (`apsys_qr_app`) n'a **aucun droit** sur `apsys_qr_archive` : il écrit
dans la principale, les triggers archivent, mais l'app ne peut ni lire ni écrire
l'archive. Vérifié : une lecture de l'archive par le compte applicatif est
**refusée**.

## Provisionnement / mise à jour

```bash
# Compte privilégié (≠ app). Sur le bench : root + MYSQL_ROOT_PASSWORD.
docker compose run --rm archive-setup
```

Idempotent : tables d'archive créées si absentes (colonnes manquantes ajoutées),
triggers recréés. **À relancer après chaque migration de schéma** (`migrate
upgrade`) pour archiver les nouvelles tables/colonnes.

> Ordre recommandé en exploitation : `migrate upgrade` → `archive-setup` →
> démarrage de l'app.

## Validation (bench)

Scénario prouvé : écriture `INSERT` → `UPDATE` → `DELETE` d'un produit via le
compte applicatif. Résultat : la principale ne contient plus la ligne (0), mais
`Serial_Number_archive` conserve **3 lignes** (`INSERT` Stock, `UPDATE` Expedie,
`DELETE` Expedie). Lecture de l'archive par le compte applicatif : **refusée**.

## Restauration

L'archive contient **tout l'historique**. Deux usages :

1. **Récupérer une ligne supprimée / une valeur antérieure** : requête directe
   dans la table d'archive concernée (filtrer par clé naturelle, trier par
   `_archive_at`).
2. **Reconstituer l'état courant d'une table** (pour remplacer la principale) :
   pour chaque clé, prendre la dernière version dont `_archive_op <> 'DELETE'`.
   Exemple pour `Serial_Number` (clé `serial`) :

   ```sql
   SELECT a.*
   FROM apsys_qr_archive.Serial_Number_archive a
   JOIN (
     SELECT serial, MAX(_archive_id) AS last_id
     FROM apsys_qr_archive.Serial_Number_archive
     GROUP BY serial
   ) last ON last.last_id = a._archive_id
   WHERE a._archive_op <> 'DELETE';
   ```

   Ces lignes constituent l'état courant restaurable dans une principale neuve.

> Pour un retour arrière complet « à une date T », filtrer sur
> `_archive_at <= T` avant de prendre la dernière version par clé.

## Production

- Utiliser un compte **`apsys_qr_archive_admin`** dédié (et non `root`) :
  `SELECT, TRIGGER` sur `apsys_qr`, et `INSERT, CREATE, ALTER, INDEX` sur
  `apsys_qr_archive`. Le compte applicatif ne reçoit **jamais** de droit sur
  l'archive (cf. `SQL_PRIVILEGES_MODEL.md`).
- Pour résister aussi à une panne matérielle (et pas seulement aux suppressions),
  placer idéalement le volume de l'archive sur un **support / hôte distinct**.
