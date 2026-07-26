"""Réconciliation des types de la base d'archive (incident 5907bebaed46).

Contexte — le défaut que ces tests verrouillent : la base d'archive append-only
est dérivée de la principale par ``scripts/setup_archive_backup.py``, qui ne
gérait que les colonnes NOUVELLES. Une colonne dont le TYPE change dans la
principale restait donc figée dans l'archive, et comme des déclencheurs
``AFTER INSERT/UPDATE/DELETE`` recopient chaque écriture, l'ancien type
REFUSAIT la nouvelle valeur — en faisant échouer l'écriture dans la base
PRINCIPALE. Constaté en production le 25/07/2026 sur les deux seuls changements
de type de tout l'historique des migrations :

- ``0021`` — ``users.role`` ``enum(...)`` → ``varchar(50)`` : archive restée en
  ``enum('superadmin','admin','operateur')``, donc ``INSERT`` d'un rôle sur
  mesure refusé (``1265 Data truncated for column 'role'``) ;
- ``0020`` — ``quality_control_rules.procedure_pdf`` ``BLOB`` → ``LONGBLOB`` :
  archive restée en ``blob`` (plafond 65 535 octets), donc toute procédure QC
  en PDF de plus de 64 Ko rejetée ou tronquée.

Pourquoi en **intégration** (MariaDB testcontainers) et pas en unitaire :
ENUM, LONGBLOB et déclencheurs n'existent pas sous SQLite — c'est précisément
parce qu'aucun banc de test ne posait les déclencheurs d'archive que le défaut
est resté invisible. Auto-skip sans Docker.

Chaque test travaille sur SON couple de bases (suffixe aléatoire), détruit en
sortie : aucun état partagé entre tests, aucun conteneur d'autrui touché.
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, text

from conftest_mariadb import start_mariadb_container
from scripts import setup_archive_backup

# Le module crée ses propres bases et se connecte en root : il ne partage aucune
# fixture MariaDB « racine », d'où le marqueur explicite (cf. le hook
# ``pytest_collection_modifyitems`` de tests/conftest.py).
pytestmark = pytest.mark.integration


# --- Socle -------------------------------------------------------------------


@pytest.fixture(scope="module")
def archive_root():
    """Conteneur MariaDB dédié, accédé en **root**.

    Le script d'archive est une étape d'exploitation PRIVILÉGIÉE : il fait
    ``CREATE DATABASE``, du DDL sur deux bases et ``CREATE TRIGGER``. Le compte
    applicatif de la fixture partagée ``mariadb_engine`` n'a pas ces droits —
    d'où un conteneur propre à ce module (arrêté en sortie ; Ryuk fait le reste).
    """
    try:
        container = start_mariadb_container()
    except Exception as exc:  # noqa: BLE001 — Docker indisponible (auto-skip)
        pytest.skip(f"Docker/MariaDB indisponible : {exc}")
        return
    try:
        yield {
            "host": container.get_container_host_ip(),
            "port": str(container.get_exposed_port(3306)),
            "password": container.root_password,
        }
    finally:
        container.stop()


@pytest.fixture()
def env(archive_root, monkeypatch):
    """Couple de bases (principale + archive) neuf, et l'environnement du script."""
    suffix = uuid.uuid4().hex[:8]
    principal = f"recon_{suffix}"
    archive = f"recon_{suffix}_archive"
    engine = create_engine(
        f"mysql+pymysql://root:{archive_root['password']}"
        f"@{archive_root['host']}:{archive_root['port']}/?charset=utf8mb4",
        future=True,
    )
    with engine.begin() as conn:
        conn.execute(text(f"CREATE DATABASE `{principal}` CHARACTER SET utf8mb4"))

    monkeypatch.setenv("APSYS_DB_HOST", archive_root["host"])
    monkeypatch.setenv("APSYS_DB_PORT", archive_root["port"])
    monkeypatch.setenv("APSYS_DB_NAME", principal)
    monkeypatch.setenv("APSYS_ARCHIVE_DB_NAME", archive)
    monkeypatch.setenv("APSYS_ARCHIVE_ADMIN_USER", "root")
    monkeypatch.setenv("APSYS_ARCHIVE_ADMIN_PASS", archive_root["password"])

    try:
        yield SimpleNamespace(engine=engine, principal=principal, archive=archive)
    finally:
        with engine.begin() as conn:
            conn.execute(text(f"DROP DATABASE IF EXISTS `{principal}`"))
            conn.execute(text(f"DROP DATABASE IF EXISTS `{archive}`"))
        engine.dispose()


def run_setup() -> int:
    """Exécute le script exactement comme le service ``archive-setup``."""
    return setup_archive_backup.main()


def column_type(env, schema: str, table: str, column: str) -> str | None:
    with env.engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT column_type FROM information_schema.columns "
                "WHERE table_schema=:s AND table_name=:t AND column_name=:c"
            ),
            {"s": schema, "t": table, "c": column},
        ).scalar()


def create_legacy_archive_table(env, table: str) -> None:
    """Recrée la table d'archive **telle que la produisait le script d'AVANT**.

    C'est-à-dire en recopiant VERBATIM les types de la principale : un ENUM de
    la principale y reste un ENUM, un BLOB y reste un BLOB. C'est l'état réel
    des bases de production, et le seul point de départ qui prouve quoi que ce
    soit — repartir d'une archive créée par le script corrigé ne reproduirait
    pas le défaut.
    """
    with env.engine.begin() as conn:
        conn.execute(
            text(f"CREATE DATABASE IF NOT EXISTS `{env.archive}` CHARACTER SET utf8mb4")
        )
        columns = setup_archive_backup._columns(conn, env.principal, table)
        col_defs = ",\n  ".join(f"`{name}` {ctype} NULL" for name, ctype in columns)
        conn.execute(
            text(
                f"""
                CREATE TABLE `{env.archive}`.`{table}_archive` (
                  `_archive_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                  `_archive_op` ENUM('INSERT','UPDATE','DELETE') NOT NULL,
                  `_archive_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
                  {col_defs},
                  PRIMARY KEY (`_archive_id`)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
        )


# --- Le cas du jour : ENUM -> VARCHAR ----------------------------------------


def test_enum_drift_no_longer_blocks_the_insert(env, capsys):
    """Reproduction de bout en bout de l'incident, puis preuve de la correction.

    L'assertion qui compte est l'``INSERT`` : comparer ``information_schema``
    montrerait un type corrigé sans prouver que l'écriture passe — or c'est
    l'écriture qui échouait en production.
    """
    with env.engine.begin() as conn:
        conn.execute(
            text(
                f"""
                CREATE TABLE `{env.principal}`.`users` (
                  `id` INT NOT NULL AUTO_INCREMENT,
                  `username` VARCHAR(80) NOT NULL,
                  `role` ENUM('superadmin','admin','operateur') NOT NULL,
                  PRIMARY KEY (`id`)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
        )
    create_legacy_archive_table(env, "users")

    # Migration 0021 : la PRINCIPALE seule est convertie.
    with env.engine.begin() as conn:
        conn.execute(
            text(f"ALTER TABLE `{env.principal}`.`users` MODIFY `role` VARCHAR(50) NOT NULL")
        )
    assert column_type(env, env.archive, "users_archive", "role").startswith("enum(")

    assert run_setup() == 0

    assert column_type(env, env.archive, "users_archive", "role") == "varchar(50)"
    report = capsys.readouterr().out
    assert "users_archive.role" in report
    assert "enum('superadmin','admin','operateur') -> varchar(50)" in report

    # Le geste qui a échoué en production : affecter un rôle sur mesure.
    with env.engine.begin() as conn:
        conn.execute(
            text(
                f"INSERT INTO `{env.principal}`.`users` (username, role) VALUES ('po', 'Manager')"
            )
        )
    with env.engine.connect() as conn:
        archived = conn.execute(
            text(
                f"SELECT `_archive_op`, `role` FROM `{env.archive}`.`users_archive` "
                "WHERE username = 'po'"
            )
        ).all()
    assert archived == [("INSERT", "Manager")]


# --- Le second cas, confirmé armé en production : BLOB -> LONGBLOB -----------


def test_blob_drift_no_longer_truncates_a_large_payload(env):
    """Une procédure QC de plus de 64 Ko doit traverser le déclencheur intacte."""
    with env.engine.begin() as conn:
        conn.execute(
            text(
                f"""
                CREATE TABLE `{env.principal}`.`quality_control_rules` (
                  `id` INT NOT NULL AUTO_INCREMENT,
                  `label` VARCHAR(120) NOT NULL,
                  `procedure_pdf` BLOB NULL,
                  PRIMARY KEY (`id`)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
        )
    create_legacy_archive_table(env, "quality_control_rules")

    # Migration 0020 : la PRINCIPALE seule passe en LONGBLOB.
    with env.engine.begin() as conn:
        conn.execute(
            text(
                f"ALTER TABLE `{env.principal}`.`quality_control_rules` "
                "MODIFY `procedure_pdf` LONGBLOB NULL"
            )
        )
    assert column_type(env, env.archive, "quality_control_rules_archive", "procedure_pdf") == "blob"

    assert run_setup() == 0

    assert (
        column_type(env, env.archive, "quality_control_rules_archive", "procedure_pdf")
        == "longblob"
    )

    payload = b"%PDF-1.7\n" + b"Q" * 200_000  # bien au-delà du plafond d'un `blob`
    with env.engine.begin() as conn:
        conn.execute(
            text(
                f"INSERT INTO `{env.principal}`.`quality_control_rules` "
                "(label, procedure_pdf) VALUES ('procedure', :blob)"
            ),
            {"blob": payload},
        )
    with env.engine.connect() as conn:
        archived = conn.execute(
            text(
                f"SELECT `procedure_pdf` FROM `{env.archive}`.`quality_control_rules_archive` "
                "WHERE label = 'procedure'"
            )
        ).scalar()
    assert len(archived) == len(payload)
    assert archived == payload


# --- Règle 1 : jamais d'ENUM ni de SET dans l'archive ------------------------


def test_archive_never_uses_enum_at_creation(env):
    """À la création aussi : l'archive est un journal, elle ne contraint rien."""
    with env.engine.begin() as conn:
        conn.execute(
            text(
                f"""
                CREATE TABLE `{env.principal}`.`vocabulaire` (
                  `id` INT NOT NULL AUTO_INCREMENT,
                  `statut` ENUM('a','b') NOT NULL,
                  `options` SET('x','y') NULL,
                  PRIMARY KEY (`id`)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
        )

    assert run_setup() == 0

    assert column_type(env, env.archive, "vocabulaire_archive", "statut") == "varchar(255)"
    assert column_type(env, env.archive, "vocabulaire_archive", "options") == "varchar(255)"

    # Et le vocabulaire peut ensuite s'élargir sans rien casser.
    with env.engine.begin() as conn:
        conn.execute(
            text(f"ALTER TABLE `{env.principal}`.`vocabulaire` MODIFY `statut` VARCHAR(50) NOT NULL")
        )
        conn.execute(
            text(f"INSERT INTO `{env.principal}`.`vocabulaire` (statut) VALUES ('valeur-neuve')")
        )
    with env.engine.connect() as conn:
        assert conn.execute(
            text(f"SELECT `statut` FROM `{env.archive}`.`vocabulaire_archive`")
        ).scalar() == "valeur-neuve"


def test_archive_never_uses_enum_after_reconciliation(env):
    """Une archive déjà en ENUM (état d'avant le correctif) en sort convertie."""
    with env.engine.begin() as conn:
        conn.execute(
            text(
                f"""
                CREATE TABLE `{env.principal}`.`vocabulaire` (
                  `id` INT NOT NULL AUTO_INCREMENT,
                  `statut` ENUM('a','b') NOT NULL,
                  PRIMARY KEY (`id`)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
        )
    create_legacy_archive_table(env, "vocabulaire")
    assert column_type(env, env.archive, "vocabulaire_archive", "statut").startswith("enum(")

    assert run_setup() == 0

    assert column_type(env, env.archive, "vocabulaire_archive", "statut") == "varchar(255)"


# --- Règle 2 : jamais de rétrécissement --------------------------------------


def test_narrower_principal_leaves_the_archive_wide_and_reports_it(env, capsys):
    """La principale a RÉTRÉCI : convertir l'archive tronquerait de l'histoire."""
    with env.engine.begin() as conn:
        conn.execute(
            text(
                f"""
                CREATE TABLE `{env.principal}`.`etiquettes` (
                  `id` INT NOT NULL AUTO_INCREMENT,
                  `libelle` VARCHAR(255) NOT NULL,
                  PRIMARY KEY (`id`)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
        )
    create_legacy_archive_table(env, "etiquettes")

    # L'archive contient déjà une valeur longue, que la principale ne peut plus porter.
    long_value = "L" * 200
    with env.engine.begin() as conn:
        conn.execute(
            text(
                f"INSERT INTO `{env.archive}`.`etiquettes_archive` (`_archive_op`, `libelle`) "
                "VALUES ('INSERT', :v)"
            ),
            {"v": long_value},
        )
        conn.execute(
            text(f"ALTER TABLE `{env.principal}`.`etiquettes` MODIFY `libelle` VARCHAR(50) NOT NULL")
        )

    assert run_setup() == 0

    assert column_type(env, env.archive, "etiquettes_archive", "libelle") == "varchar(255)"
    with env.engine.connect() as conn:
        assert conn.execute(
            text(f"SELECT `libelle` FROM `{env.archive}`.`etiquettes_archive`")
        ).scalar() == long_value

    report = capsys.readouterr().out
    assert "Divergences LAISSÉES EN PLACE" in report
    assert "etiquettes_archive.libelle" in report


# --- Idempotence --------------------------------------------------------------


def test_second_run_produces_no_alter(env, capsys):
    """Deux exécutions de suite : la seconde ne réconcilie plus rien.

    Un ``ALTER`` inutile réécrit toute une table d'archive volumineuse à chaque
    déploiement — le comparateur doit tolérer les formes équivalentes.
    """
    with env.engine.begin() as conn:
        conn.execute(
            text(
                f"""
                CREATE TABLE `{env.principal}`.`melange` (
                  `id` INT NOT NULL AUTO_INCREMENT,
                  `compteur` INT(11) NOT NULL,
                  `gros` BIGINT UNSIGNED NULL,
                  `statut` ENUM('a','b') NOT NULL,
                  `libelle` VARCHAR(120) NULL,
                  `donnee` LONGBLOB NULL,
                  `quand` DATETIME(6) NULL,
                  `montant` DECIMAL(10,2) NULL,
                  PRIMARY KEY (`id`)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
        )
    create_legacy_archive_table(env, "melange")

    assert run_setup() == 0
    capsys.readouterr()
    before = {
        name: column_type(env, env.archive, "melange_archive", name)
        for name in ("id", "compteur", "gros", "statut", "libelle", "donnee", "quand", "montant")
    }

    assert run_setup() == 0
    report = capsys.readouterr().out

    after = {
        name: column_type(env, env.archive, "melange_archive", name) for name in before
    }
    assert after == before
    assert "Types réconciliés : aucun" in report
    assert "Divergences LAISSÉES EN PLACE" not in report


# --- Non-régression : colonne nouvelle ---------------------------------------


def test_new_column_is_still_added(env):
    """Le comportement historique (``ADD COLUMN``) ne régresse pas."""
    with env.engine.begin() as conn:
        conn.execute(
            text(
                f"""
                CREATE TABLE `{env.principal}`.`produits` (
                  `id` INT NOT NULL AUTO_INCREMENT,
                  `serial` VARCHAR(80) NOT NULL,
                  PRIMARY KEY (`id`)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
        )
    assert run_setup() == 0

    with env.engine.begin() as conn:
        conn.execute(
            text(f"ALTER TABLE `{env.principal}`.`produits` ADD COLUMN `emplacement` VARCHAR(120) NULL")
        )
    assert run_setup() == 0

    assert column_type(env, env.archive, "produits_archive", "emplacement") == "varchar(120)"
    with env.engine.begin() as conn:
        conn.execute(
            text(
                f"INSERT INTO `{env.principal}`.`produits` (serial, emplacement) "
                "VALUES ('SN-1', 'Atelier')"
            )
        )
    with env.engine.connect() as conn:
        assert conn.execute(
            text(f"SELECT `emplacement` FROM `{env.archive}`.`produits_archive`")
        ).scalar() == "Atelier"
