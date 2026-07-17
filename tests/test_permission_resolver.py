"""Tests du résolveur de permissions et du chargement de la carte des rôles.

Deux niveaux :
- unitaire pur (aucune base) : superadmin = tout, rôle inconnu = rien, permission
  inconnue refusée + journalisée ;
- intégration SQLite : ``RoleRepository.permission_map`` alimente le résolveur, et
  le résolveur reste un instantané (cache par requête : insensible aux écritures
  postérieures à sa construction).
"""

from __future__ import annotations

import logging

from sqlalchemy import text

from app.domain.models import Role, RolePermission
from app.domain.permissions import ALL_PERMISSIONS
from app.domain.repositories import RoleRepository
from app.domain.services.permission_resolver import PermissionResolver


def _reset_roles(db) -> None:
    """Repart d'une table ``roles`` vide (le listener conftest sème les 3 rôles
    système à ``create_all`` ; ces tests unitaires veulent un contenu maîtrisé)."""
    db.execute(text("DELETE FROM role_permissions"))
    db.execute(text("DELETE FROM roles"))
    db.flush()


def test_superadmin_has_every_permission():
    resolver = PermissionResolver({})  # même sans aucune ligne en base
    assert resolver.permissions_for("superadmin") == ALL_PERMISSIONS
    for permission in ALL_PERMISSIONS:
        assert resolver.has("superadmin", permission)


def test_known_role_returns_its_permissions():
    resolver = PermissionResolver({"operateur": {"scan.utiliser", "qc.effectuer"}})
    assert resolver.permissions_for("operateur") == frozenset(
        {"scan.utiliser", "qc.effectuer"}
    )
    assert resolver.has("operateur", "scan.utiliser")
    assert not resolver.has("operateur", "produits.creer")


def test_unknown_role_has_no_permission():
    resolver = PermissionResolver({"admin": {"produits.creer"}})
    assert resolver.permissions_for("fantome") == frozenset()
    assert not resolver.has("fantome", "produits.creer")


def test_unknown_permission_is_refused_and_logged(caplog):
    from app.domain.services.permission_resolver import logger as resolver_logger

    # Robustesse suite complète : les tests de migration Alembic appellent
    # ``fileConfig`` (``disable_existing_loggers=True`` par défaut), ce qui désactive
    # ce logger — créé à l'import — pour le reste de la session. On le réactive
    # explicitement (en production l'app ne passe jamais par le fileConfig d'Alembic).
    resolver_logger.disabled = False
    resolver = PermissionResolver({"admin": {"produits.creer"}})
    with caplog.at_level(logging.WARNING, logger=resolver_logger.name):
        # Même le superadmin est refusé sur une permission hors registre.
        assert not resolver.has("superadmin", "produits.inexistant")
        assert not resolver.has("admin", "produits.inexistant")
    assert "Permission inconnue" in caplog.text


def test_resolver_is_immutable_snapshot():
    """Modifier le mapping source après construction ne change pas le résolveur."""
    source: dict[str, set[str]] = {"operateur": {"scan.utiliser"}}
    resolver = PermissionResolver(source)
    source["operateur"].add("produits.creer")  # écriture postérieure
    source["nouveau"] = {"qc.effectuer"}
    assert not resolver.has("operateur", "produits.creer")
    assert resolver.permissions_for("nouveau") == frozenset()


def _seed_role(db, name: str, permissions: tuple[str, ...], *, is_system: bool = False) -> None:
    role = Role(name=name, is_system=is_system)
    db.add(role)
    db.flush()
    for permission in permissions:
        db.add(RolePermission(role_id=role.id, permission=permission))
    db.flush()


def test_permission_map_and_resolver_over_repository(db_session):
    """La carte issue du repository alimente correctement le résolveur (SQLite)."""
    _reset_roles(db_session)
    _seed_role(db_session, "superadmin", (), is_system=True)
    _seed_role(
        db_session,
        "operateur",
        ("scan.utiliser", "qc.effectuer"),
        is_system=True,
    )
    _seed_role(db_session, "controle", ("qc.effectuer", "qc.administrer"))

    mapping = RoleRepository(db_session).permission_map()
    # Un rôle sans permission (superadmin) apparaît avec un ensemble vide.
    assert mapping["superadmin"] == frozenset()
    assert mapping["operateur"] == frozenset({"scan.utiliser", "qc.effectuer"})
    assert mapping["controle"] == frozenset({"qc.effectuer", "qc.administrer"})

    resolver = PermissionResolver(mapping)
    assert resolver.has("superadmin", "reglages.systeme")  # superadmin = tout
    assert resolver.has("controle", "qc.administrer")
    assert not resolver.has("controle", "produits.creer")
    assert not resolver.has("operateur", "qc.administrer")


def test_resolver_snapshot_ignores_later_db_writes(db_session):
    """Cache par requête : le résolveur construit ne voit pas une permission
    ajoutée en base après coup (il faut reconstruire à la requête suivante)."""
    _reset_roles(db_session)
    _seed_role(db_session, "controle", ("qc.effectuer",))
    resolver = PermissionResolver(RoleRepository(db_session).permission_map())
    assert not resolver.has("controle", "qc.administrer")

    role = RoleRepository(db_session).find_by_name("controle")
    db_session.add(RolePermission(role_id=role.id, permission="qc.administrer"))
    db_session.flush()

    # L'ancien résolveur reste sur son instantané…
    assert not resolver.has("controle", "qc.administrer")
    # …un nouveau (nouvelle requête) voit la mise à jour.
    fresh = PermissionResolver(RoleRepository(db_session).permission_map())
    assert fresh.has("controle", "qc.administrer")
