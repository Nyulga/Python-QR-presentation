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
est idempotent : tables d'archive créées si absentes (colonnes manquantes
ajoutées), triggers recréés à chaque passage. À relancer après toute migration
de schéma de la principale.

Connexion (compte privilégié, distinct du compte applicatif) :
    APSYS_DB_HOST, APSYS_DB_PORT, APSYS_DB_NAME   (principale ; défauts db/3306/apsys_qr)
    APSYS_ARCHIVE_DB_NAME                          (défaut : <principale>_archive)
    APSYS_ARCHIVE_ADMIN_USER, APSYS_ARCHIVE_ADMIN_PASS  (compte avec DDL + TRIGGER)
"""

from __future__ import annotations

import os
import sys
from urllib.parse import quote_plus

from sqlalchemy import create_engine, text

# Tables techniques à ne pas archiver.
_EXCLUDE = {"alembic_version"}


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


def _archive_columns(conn, schema: str, table: str) -> set[str]:
    rows = conn.execute(
        text(
            """
            SELECT column_name FROM information_schema.columns
            WHERE table_schema = :s AND table_name = :t
            """
        ),
        {"s": schema, "t": table},
    ).scalars()
    return set(rows)


def _ensure_archive_table(conn, archive_db: str, table: str, columns: list[tuple[str, str]]) -> None:
    arch = f"{table}_archive"
    col_defs = ",\n  ".join(f"`{name}` {ctype} NULL" for name, ctype in columns)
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
    # Évolution de schéma : ajoute les colonnes apparues dans la principale.
    existing = _archive_columns(conn, archive_db, arch)
    for name, ctype in columns:
        if name not in existing:
            conn.execute(
                text(f"ALTER TABLE `{archive_db}`.`{arch}` ADD COLUMN `{name}` {ctype} NULL")
            )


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
            for table in tables:
                columns = _columns(conn, cfg["principal"], table)
                col_names = [c[0] for c in columns]
                _ensure_archive_table(conn, cfg["archive"], table, columns)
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
