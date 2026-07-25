"""Provisionne la base d'ARCHIVE append-only de la base principale (mission backup).

Objectif : chaque écriture (INSERT / UPDATE / DELETE) sur la base principale est
recopiée dans une base séparée ``apsys_qr_archive``, **inaccessible depuis
l'application** (le compte applicatif n'y a aucun droit). L'archive est
**append-only** : on n'y fait que des INSERT, jamais de suppression — même une
ligne supprimée de la principale reste conservée dans l'archive (avec
l'opération ``DELETE`` et son horodatage). C'est le backup total de la
principale, restaurable.

Mécanisme : pour chaque table de la principale, une table ``<t>_archive`` dans la
base d'archive + 3 triggers ``AFTER INSERT/UPDATE/DELETE`` qui y insèrent la
ligne (valeurs NEW pour insert/update, OLD pour delete). Les triggers s'exécutent
avec les privilèges de leur DEFINER (le compte privilégié qui lance ce script),
pas ceux de l'application : l'app peut donc écrire dans la principale sans aucun
accès à l'archive.

Ce script est une étape d'EXPLOITATION privilégiée (jamais lancée par l'app). Il
est idempotent : tables d'archive créées si absentes, colonnes manquantes
ajoutées, **types des colonnes existantes réconciliés** avec la principale
(cf. « Réconciliation des types » plus bas), triggers recréés à chaque passage.
Une seconde exécution consécutive ne produit AUCUN ``ALTER``. À relancer après
toute migration de schéma de la principale — c'est la SEULE façon de réparer
l'archive, qui n'est pas gouvernée par Alembic.

Connexion (compte privilégié, distinct du compte applicatif) :
    APSYS_DB_HOST, APSYS_DB_PORT, APSYS_DB_NAME   (principale ; défauts db/3306/apsys_qr)
    APSYS_ARCHIVE_DB_NAME                          (défaut : <principale>_archive)
    APSYS_ARCHIVE_ADMIN_USER, APSYS_ARCHIVE_ADMIN_PASS  (compte avec DDL + TRIGGER)
"""

from __future__ import annotations

import os
import re
import sys
from urllib.parse import quote_plus

from sqlalchemy import create_engine, text

# Tables techniques à ne pas archiver.
_EXCLUDE = {"alembic_version"}

# --- Réconciliation des types (incident 5907bebaed46) -----------------------
#
# L'archive est un JOURNAL D'HISTOIRE : elle doit accepter tout ce que la
# principale a accepté, y compris des valeurs devenues invalides depuis. Elle ne
# valide rien et ne contraint rien. Jusqu'ici le script ne gérait que les
# colonnes NOUVELLES : une colonne dont le TYPE change dans la principale
# restait figée dans l'archive, et le déclencheur `AFTER INSERT` faisait alors
# ÉCHOUER l'écriture dans la PRINCIPALE (erreur 1265 sur `users.role`, confirmée
# en production le 25/07/2026 ; `quality_control_rules.procedure_pdf` resté en
# `blob` face à un `longblob` en était le second cas).

_ENUM_OR_SET = re.compile(r"^\s*(?:enum|set)\s*\(", re.IGNORECASE)

# Un ENUM/SET de la principale devient TOUJOURS ce type dans l'archive : le
# vocabulaire d'un ENUM évolue (rôles sur mesure, statuts…), et l'archive doit
# survivre à ces évolutions sans intervention.
_ARCHIVE_OPEN_TYPE = "varchar(255)"

_INTEGER_TYPES = ("tinyint", "smallint", "mediumint", "int", "integer", "bigint")

# Capacité conservatrice, exprimée dans une SEULE échelle (nombre de caractères
# ou d'octets stockables), pour pouvoir comparer même des familles différentes
# (un `int` tient dans 20 caractères : le convertir en `varchar(50)` n'ôte rien,
# l'inverse si). Sert UNIQUEMENT à la règle « jamais de rétrécissement ».
_LOB_CAPACITY = {
    "tinytext": 255,
    "text": 65535,
    "mediumtext": 16777215,
    "longtext": 4294967295,
    "tinyblob": 255,
    "blob": 65535,
    "mediumblob": 16777215,
    "longblob": 4294967295,
}
_INTEGER_CAPACITY = {
    "tinyint": 4,
    "smallint": 6,
    "mediumint": 8,
    "int": 11,
    "integer": 11,
    "bigint": 20,
}
_QUOTED_LITERAL = re.compile(r"'((?:[^'\\]|\\.|'')*)'")


def _env() -> dict[str, str]:
    host = os.environ.get("APSYS_DB_HOST", "db")
    port = os.environ.get("APSYS_DB_PORT", "3306")
    principal = os.environ.get("APSYS_DB_NAME", "apsys_qr")
    archive = os.environ.get("APSYS_ARCHIVE_DB_NAME", f"{principal}_archive")
    try:
        user = os.environ["APSYS_ARCHIVE_ADMIN_USER"]
        password = os.environ["APSYS_ARCHIVE_ADMIN_PASS"]
    except KeyError as exc:
        raise SystemExit(
            f"Variable d'environnement manquante : {exc}. "
            "Renseigner APSYS_ARCHIVE_ADMIN_USER / APSYS_ARCHIVE_ADMIN_PASS "
            "(compte privilégié, distinct du compte applicatif)."
        ) from exc
    return {
        "host": host,
        "port": port,
        "principal": principal,
        "archive": archive,
        "user": user,
        "password": password,
    }


def _admin_url(cfg: dict[str, str]) -> str:
    return (
        f"mysql+pymysql://{quote_plus(cfg['user'])}:{quote_plus(cfg['password'])}"
        f"@{cfg['host']}:{cfg['port']}/?charset=utf8mb4"
    )


def _base_tables(conn, schema: str) -> list[str]:
    rows = conn.execute(
        text(
            """
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = :s AND table_type = 'BASE TABLE'
            ORDER BY table_name
            """
        ),
        {"s": schema},
    ).scalars()
    return [t for t in rows if t not in _EXCLUDE]


def _columns(conn, schema: str, table: str) -> list[tuple[str, str]]:
    rows = conn.execute(
        text(
            """
            SELECT column_name, column_type FROM information_schema.columns
            WHERE table_schema = :s AND table_name = :t
            ORDER BY ordinal_position
            """
        ),
        {"s": schema, "t": table},
    ).all()
    return [(r[0], r[1]) for r in rows]


def _archive_column_types(conn, schema: str, table: str) -> dict[str, str]:
    rows = conn.execute(
        text(
            """
            SELECT column_name, column_type FROM information_schema.columns
            WHERE table_schema = :s AND table_name = :t
            """
        ),
        {"s": schema, "t": table},
    ).all()
    return {r[0]: r[1] for r in rows}


def _archive_type(column_type: str) -> str:
    """Type que la colonne doit porter DANS L'ARCHIVE (règle 1 : jamais d'ENUM/SET).

    Ne s'applique qu'aux colonnes recopiées de la principale ; les colonnes de
    service de l'archive (``_archive_op``) ne passent pas par ici — leur
    vocabulaire est figé par ce script lui-même, pas par le métier.
    """
    if _ENUM_OR_SET.match(column_type):
        return _ARCHIVE_OPEN_TYPE
    return column_type


def _normalized_type(column_type: str) -> str:
    """Forme canonique d'un type, pour ne pas « corriger » en boucle des types
    déjà équivalents (un ``ALTER`` inutile réécrit toute une table volumineuse).

    Tolère : la casse, les espaces multiples, la largeur d'affichage des entiers
    (``int(11)`` ≡ ``int`` — MariaDB la rend, MySQL 8 ne la rend plus), et un
    éventuel ``character set`` / ``collate`` accolé au type.
    """
    normalized = re.sub(r"\s+", " ", column_type.strip().lower())
    normalized = re.sub(r" ?character set [a-z0-9_]+", "", normalized)
    normalized = re.sub(r" ?collate [a-z0-9_]+", "", normalized)
    normalized = re.sub(rf"^({'|'.join(_INTEGER_TYPES)})\(\d+\)", r"\1", normalized)
    if normalized.startswith("integer"):
        normalized = "int" + normalized[len("integer") :]
    return normalized.strip()


def _capacity(column_type: str) -> int | None:
    """Capacité conservatrice d'un type, ou ``None`` si non comparable.

    ``None`` (dates, décimaux, flottants…) signifie « je ne sais pas comparer » :
    la réconciliation applique alors le type de la principale, qui reste la
    source de vérité. La comparaison n'est pas une équivalence d'octets exacte
    mais un ORDRE : elle sert à répondre à une seule question — « ce changement
    peut-il tronquer de l'histoire déjà écrite ? ».
    """
    normalized = _normalized_type(column_type)
    base_match = re.match(r"^([a-z]+)", normalized)
    if base_match is None:
        return None
    base = base_match.group(1)

    if base in _LOB_CAPACITY:
        return _LOB_CAPACITY[base]
    if base in _INTEGER_CAPACITY:
        return _INTEGER_CAPACITY[base]
    if base in {"varchar", "char", "varbinary", "binary"}:
        length = re.search(r"\((\d+)\)", normalized)
        return int(length.group(1)) if length else None
    if base in {"enum", "set"}:
        literals = _QUOTED_LITERAL.findall(normalized)
        if not literals:
            return None
        if base == "enum":
            # Un ENUM ne stocke qu'UNE valeur : sa plus longue.
            return max(len(value) for value in literals)
        # Un SET stocke une COMBINAISON de membres, séparés par des virgules :
        # sa capacité réelle est la somme, pas le maximum. Sous-estimer ici
        # laisserait passer un ALTER qui tronquerait de l'histoire.
        return sum(len(value) for value in literals) + len(literals) - 1
    return None


def _would_shrink(desired: str, current: str) -> bool:
    """Vrai si passer de ``current`` à ``desired`` peut tronquer de l'histoire."""
    target = _capacity(desired)
    present = _capacity(current)
    if target is None or present is None:
        return False
    return target < present


def _ensure_archive_table(
    conn, archive_db: str, table: str, columns: list[tuple[str, str]]
) -> list[tuple[str, str, str, str, str]]:
    """Crée/aligne la table d'archive ; retourne le journal des gestes effectués.

    Chaque entrée est ``(action, table, colonne, type_avant, type_après)`` avec
    ``action`` dans ``{"add", "reconcile", "keep"}`` — ``keep`` = divergence
    laissée VOLONTAIREMENT en place au titre de la règle « jamais de
    rétrécissement ». Le compte-rendu est remonté à ``main()`` : un déploiement
    qui répare silencieusement une base de production est un déploiement qu'on
    ne sait pas auditer.
    """
    arch = f"{table}_archive"
    col_defs = ",\n  ".join(f"`{name}` {_archive_type(ctype)} NULL" for name, ctype in columns)
    has_id = any(name == "id" for name, _ in columns)
    has_serial = any(name == "serial" for name, _ in columns)
    extra_index = ""
    if has_id:
        extra_index += ",\n  KEY `idx_src_id` (`id`)"
    if has_serial:
        extra_index += ",\n  KEY `idx_src_serial` (`serial`)"
    conn.execute(
        text(
            f"""
            CREATE TABLE IF NOT EXISTS `{archive_db}`.`{arch}` (
              `_archive_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
              `_archive_op` ENUM('INSERT','UPDATE','DELETE') NOT NULL,
              `_archive_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
              {col_defs},
              PRIMARY KEY (`_archive_id`),
              KEY `idx_archive_at` (`_archive_at`){extra_index}
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """
        )
    )
    # Évolution de schéma : colonnes apparues dans la principale, PUIS types des
    # colonnes déjà présentes (l'omission historique — cf. en-tête de section).
    journal: list[tuple[str, str, str, str, str]] = []
    existing = _archive_column_types(conn, archive_db, arch)
    for name, ctype in columns:
        desired = _archive_type(ctype)
        current = existing.get(name)

        if current is None:
            conn.execute(
                text(f"ALTER TABLE `{archive_db}`.`{arch}` ADD COLUMN `{name}` {desired} NULL")
            )
            journal.append(("add", table, name, "", desired))
            continue

        if _normalized_type(current) == _normalized_type(desired):
            continue

        if _would_shrink(desired, current):
            # Règle 2 : la principale s'est RÉTRÉCIE. Convertir l'archive
            # tronquerait de l'histoire déjà enregistrée — on laisse la colonne
            # large et on signale la divergence.
            journal.append(("keep", table, name, current, desired))
            continue

        # Règle 4 : les colonnes d'archive restent NULLables (une ligne DELETE
        # peut n'avoir qu'une partie des valeurs) — vrai à la création comme ici.
        conn.execute(
            text(
                f"ALTER TABLE `{archive_db}`.`{arch}` "
                f"MODIFY COLUMN `{name}` {desired} NULL"
            )
        )
        journal.append(("reconcile", table, name, current, desired))

    return journal


def _ensure_triggers(conn, principal_db: str, archive_db: str, table: str, col_names: list[str]) -> None:
    arch = f"{table}_archive"
    col_list = ", ".join(f"`{c}`" for c in col_names)

    def _create(suffix: str, event: str, alias: str) -> None:
        trigger = f"{table}_arch_{suffix}"
        values = ", ".join(f"{alias}.`{c}`" for c in col_names)
        op = {"ai": "INSERT", "au": "UPDATE", "ad": "DELETE"}[suffix]
        conn.execute(text(f"DROP TRIGGER IF EXISTS `{principal_db}`.`{trigger}`"))
        conn.execute(
            text(
                f"CREATE TRIGGER `{principal_db}`.`{trigger}` "
                f"AFTER {event} ON `{principal_db}`.`{table}` FOR EACH ROW "
                f"INSERT INTO `{archive_db}`.`{arch}` (`_archive_op`, {col_list}) "
                f"VALUES ('{op}', {values})"
            )
        )

    _create("ai", "INSERT", "NEW")
    _create("au", "UPDATE", "NEW")
    _create("ad", "DELETE", "OLD")


def _baseline_snapshot_if_empty(conn, archive_db: str, principal_db: str, table: str, col_names: list[str]) -> int:
    """Snapshot initial : si l'archive de la table est vide, on y copie l'état
    courant de la principale (op ``INSERT``). Garantit un backup TOTAL dès la
    première installation (les données déjà présentes sont archivées). Idempotent :
    sur une archive déjà alimentée, ne fait rien.
    """
    arch = f"{table}_archive"
    already = conn.execute(text(f"SELECT COUNT(*) FROM `{archive_db}`.`{arch}`")).scalar()
    if already:
        return 0
    col_list = ", ".join(f"`{c}`" for c in col_names)
    src_list = ", ".join(f"p.`{c}`" for c in col_names)
    inserted = conn.execute(
        text(
            f"INSERT INTO `{archive_db}`.`{arch}` (`_archive_op`, {col_list}) "
            f"SELECT 'INSERT', {src_list} FROM `{principal_db}`.`{table}` p"
        )
    ).rowcount
    return int(inserted or 0)


def main() -> int:
    cfg = _env()
    engine = create_engine(_admin_url(cfg), future=True)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    f"CREATE DATABASE IF NOT EXISTS `{cfg['archive']}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )
            )
            tables = _base_tables(conn, cfg["principal"])
            snapshot_total = 0
            journal: list[tuple[str, str, str, str, str]] = []
            for table in tables:
                columns = _columns(conn, cfg["principal"], table)
                col_names = [c[0] for c in columns]
                # La réconciliation des types a lieu AVANT la recréation des
                # déclencheurs : ceux-ci écrivent dans des colonnes qui doivent
                # déjà être au bon type.
                journal += _ensure_archive_table(conn, cfg["archive"], table, columns)
                _ensure_triggers(conn, cfg["principal"], cfg["archive"], table, col_names)
                snapshot_total += _baseline_snapshot_if_empty(
                    conn, cfg["archive"], cfg["principal"], table, col_names
                )
    except Exception as error:  # noqa: BLE001 — message lisible côté opérateur
        print(f"Échec configuration archive : {error.__class__.__name__}: {error}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()

    print(
        f"Archive append-only '{cfg['archive']}' configurée : {len(tables)} tables "
        f"+ triggers AFTER INSERT/UPDATE/DELETE ; snapshot initial : {snapshot_total} lignes. "
        "Le compte applicatif n'y a aucun accès."
    )
    _print_schema_journal(journal)
    return 0


def _print_schema_journal(journal: list[tuple[str, str, str, str, str]]) -> None:
    """Nomme chaque geste de schéma : ajouts, types réconciliés, divergences laissées."""
    added = [entry for entry in journal if entry[0] == "add"]
    reconciled = [entry for entry in journal if entry[0] == "reconcile"]
    kept = [entry for entry in journal if entry[0] == "keep"]

    if added:
        print(f"Colonnes ajoutées ({len(added)}) :")
        for _, table, column, _, desired in added:
            print(f"  + {table}.{column} : {desired}")

    if reconciled:
        print(f"Types réconciliés ({len(reconciled)}) :")
        for _, table, column, current, desired in reconciled:
            print(f"  ~ {table}_archive.{column} : {current} -> {desired}")
    else:
        print("Types réconciliés : aucun (archive déjà alignée sur la principale).")

    if kept:
        print(
            f"Divergences LAISSÉES EN PLACE ({len(kept)}) — la principale s'est "
            "rétrécie, convertir l'archive tronquerait de l'histoire déjà écrite :"
        )
        for _, table, column, current, desired in kept:
            print(f"  = {table}_archive.{column} : conservé en {current} (principale : {desired})")


if __name__ == "__main__":
    raise SystemExit(main())
