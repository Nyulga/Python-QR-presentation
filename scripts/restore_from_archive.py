"""Restauration depuis l'ARCHIVE append-only — outil SUPERADMIN uniquement.

Reconstruit l'état d'une base principale à partir de ``apsys_qr_archive`` (le
backup total). Réservé au **superadmin / exploitant** : nécessite les
identifiants privilégiés de l'archive (``APSYS_ARCHIVE_ADMIN_*``) que
l'application ne possède pas. N'est JAMAIS exposé dans l'application (l'app n'a
aucun accès à l'archive) — c'est une commande d'exploitation.

Par sécurité, la restauration écrit dans une base **cible neuve** (par défaut
``<principale>_restored``) et REFUSE d'écraser la base principale en place : le
superadmin valide la base restaurée puis la promeut manuellement si besoin.

Reconstruction : pour chaque table, on prend la **dernière version de chaque
ligne** (par ``id``) dont la dernière opération n'est pas ``DELETE`` (et, si
``--at`` est fourni, antérieure ou égale à cet instant). Les lignes supprimées
de la principale sont donc naturellement exclues de l'état courant — mais elles
restent dans l'archive (rien n'y est effacé).

Usage (superadmin, identifiants privilégiés) :
    docker compose run --rm archive-restore --target-db apsys_qr_restored
    docker compose run --rm archive-restore --at "2026-06-29 08:00:00"
    docker compose run --rm archive-restore --tables Serial_Number,bundles

Connexion :
    APSYS_DB_HOST, APSYS_DB_PORT, APSYS_DB_NAME            (principale)
    APSYS_ARCHIVE_DB_NAME                                  (défaut <principale>_archive)
    APSYS_ARCHIVE_ADMIN_USER, APSYS_ARCHIVE_ADMIN_PASS     (compte privilégié)
"""

from __future__ import annotations

import argparse
import os
import sys
from urllib.parse import quote_plus

from sqlalchemy import create_engine, text

_EXCLUDE = {"alembic_version"}


def _cfg() -> dict[str, str]:
    principal = os.environ.get("APSYS_DB_NAME", "apsys_qr")
    try:
        user = os.environ["APSYS_ARCHIVE_ADMIN_USER"]
        password = os.environ["APSYS_ARCHIVE_ADMIN_PASS"]
    except KeyError as exc:
        raise SystemExit(
            f"Variable d'environnement manquante : {exc}. Outil réservé au superadmin "
            "(APSYS_ARCHIVE_ADMIN_USER / APSYS_ARCHIVE_ADMIN_PASS requis)."
        ) from exc
    return {
        "host": os.environ.get("APSYS_DB_HOST", "db"),
        "port": os.environ.get("APSYS_DB_PORT", "3306"),
        "principal": principal,
        "archive": os.environ.get("APSYS_ARCHIVE_DB_NAME", f"{principal}_archive"),
        "user": user,
        "password": password,
    }


def _url(cfg: dict[str, str]) -> str:
    return (
        f"mysql+pymysql://{quote_plus(cfg['user'])}:{quote_plus(cfg['password'])}"
        f"@{cfg['host']}:{cfg['port']}/?charset=utf8mb4"
    )


def _principal_tables(conn, schema: str) -> list[str]:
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


def _columns(conn, schema: str, table: str) -> list[str]:
    rows = conn.execute(
        text(
            """
            SELECT column_name FROM information_schema.columns
            WHERE table_schema = :s AND table_name = :t
            ORDER BY ordinal_position
            """
        ),
        {"s": schema, "t": table},
    ).scalars()
    return list(rows)


def _has_archive_table(conn, archive_db: str, table: str) -> bool:
    return bool(
        conn.execute(
            text(
                """
                SELECT COUNT(*) FROM information_schema.tables
                WHERE table_schema = :s AND table_name = :t
                """
            ),
            {"s": archive_db, "t": f"{table}_archive"},
        ).scalar()
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Restauration depuis l'archive append-only (superadmin).")
    parser.add_argument("--target-db", default=None, help="Base cible (défaut <principale>_restored).")
    parser.add_argument("--at", default=None, help="Instant de restauration (YYYY-MM-DD HH:MM:SS). Défaut : dernier état.")
    parser.add_argument("--tables", default=None, help="Sous-ensemble de tables (séparées par des virgules).")
    args = parser.parse_args(argv)

    cfg = _cfg()
    target = args.target_db or f"{cfg['principal']}_restored"
    if target == cfg["principal"]:
        print(
            "Refus : la cible ne peut pas être la base principale elle-même. "
            "Restaurer dans une base neuve puis promouvoir manuellement.",
            file=sys.stderr,
        )
        return 2
    at = args.at or "9999-12-31 23:59:59"
    only = {t.strip() for t in args.tables.split(",")} if args.tables else None

    engine = create_engine(_url(cfg), future=True)
    summary: dict[str, int] = {}
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    f"CREATE DATABASE IF NOT EXISTS `{target}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )
            )
            tables = _principal_tables(conn, cfg["principal"])
            if only:
                tables = [t for t in tables if t in only]
            conn.execute(text("SET FOREIGN_KEY_CHECKS=0"))
            for table in tables:
                if not _has_archive_table(conn, cfg["archive"], table):
                    continue
                # Structure : copie de la principale (CREATE TABLE LIKE ne copie pas les FK).
                conn.execute(
                    text(f"CREATE TABLE IF NOT EXISTS `{target}`.`{table}` LIKE `{cfg['principal']}`.`{table}`")
                )
                conn.execute(text(f"DELETE FROM `{target}`.`{table}`"))
                cols = _columns(conn, cfg["principal"], table)
                if "id" not in cols:
                    continue  # natural key absente : table non reconstructible par id
                col_list = ", ".join(f"`{c}`" for c in cols)
                select_list = ", ".join(f"a.`{c}`" for c in cols)
                inserted = conn.execute(
                    text(
                        f"""
                        INSERT INTO `{target}`.`{table}` ({col_list})
                        SELECT {select_list}
                        FROM `{cfg['archive']}`.`{table}_archive` a
                        JOIN (
                          SELECT `id`, MAX(`_archive_id`) AS last_id
                          FROM `{cfg['archive']}`.`{table}_archive`
                          WHERE `_archive_at` <= :at
                          GROUP BY `id`
                        ) m ON m.last_id = a.`_archive_id`
                        WHERE a.`_archive_op` <> 'DELETE'
                        """
                    ),
                    {"at": at},
                ).rowcount
                summary[table] = int(inserted or 0)
            conn.execute(text("SET FOREIGN_KEY_CHECKS=1"))
    except Exception as error:  # noqa: BLE001 — message lisible côté opérateur
        print(f"Échec de la restauration : {error.__class__.__name__}: {error}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()

    total = sum(summary.values())
    print(
        f"Restauration vers '{target}' terminée (instant <= {at}) : "
        f"{len(summary)} tables, {total} lignes reconstruites."
    )
    for table, count in sorted(summary.items()):
        if count:
            print(f"  {table}: {count}")
    print(
        "\nVérifier la base restaurée, puis la promouvoir manuellement si besoin "
        "(la base principale n'a PAS été modifiée)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
