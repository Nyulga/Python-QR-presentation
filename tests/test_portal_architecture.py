"""Garde-fous d'architecture du module portail (spec §15 « tests d'architecture »).

Vérifications STATIQUES (lecture des sources, aucun import exécuté) :
- le DOMAINE portail (``app/domain/portal``) n'importe ni FastAPI/Starlette,
  ni SQLAlchemy/pymysql, ni httpx — domaine pur stdlib ;
- les CAS D'USAGE (``app/application/portal``) n'importent aucun framework
  HTTP/ORM, n'utilisent ni ``Request``/``Response`` ni ``SessionLocal`` ni
  ``request.session``, et ne dépendent QUE des ports (jamais des
  implémentations ``app/domain/portal_repositories/portal_*``) — DIP spec §14 ;
- les REPOSITORIES portail n'importent pas la couche application (sens unique
  des dépendances).

Frontière contrôlée = imports DIRECTS des fichiers du module (les primitives
partagées ``app/core/security`` restent permises à la couche application).

Note Lot 6 : les repositories portail vivent dans ``app/domain/portal_repositories/``
(PAS ``app/domain/repositories/``, qui agrège tous les repositories de la base
PRINCIPALE dans son ``__init__.py`` — importer un sous-module par ce paquet
exécute l'agrégateur en entier, ce qui aurait recouplé l'application publique à
la base principale par effet de bord ; cf. ``tests/test_portal_isolation.py``).
"""

from __future__ import annotations

import re
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1] / "app"
PORTAL_DOMAIN_DIR = APP_DIR / "domain" / "portal"
PORTAL_APPLICATION_DIR = APP_DIR / "application" / "portal"
PORTAL_REPOSITORY_FILES = sorted((APP_DIR / "domain" / "portal_repositories").glob("portal_*.py"))

# Frameworks interdits en imports directs (HTTP, ORM, clients réseau).
_FORBIDDEN_FRAMEWORK_IMPORT = re.compile(
    r"^\s*(?:from|import)\s+(fastapi|starlette|sqlalchemy|pymysql|httpx)\b",
    re.MULTILINE,
)
# Interdits d'usage dans les cas d'usage (spec §14) — sensibles à la casse :
# ``request_id`` (minuscule) reste évidemment permis.
_FORBIDDEN_USECASE_TOKENS = (
    re.compile(r"\bSessionLocal\b"),
    re.compile(r"request\.session"),
    re.compile(r"\bRequest\b"),
    re.compile(r"\bResponse\b"),
)


def _sources(paths: list[Path]) -> dict[str, str]:
    assert paths, "aucun fichier à contrôler — arborescence portail déplacée ?"
    return {path.name: path.read_text(encoding="utf-8") for path in paths}


def test_portal_domain_reste_pur():
    """Le domaine portail ne dépend d'aucun framework (stdlib uniquement)."""
    for name, source in _sources(sorted(PORTAL_DOMAIN_DIR.glob("*.py"))).items():
        match = _FORBIDDEN_FRAMEWORK_IMPORT.search(source)
        assert match is None, (
            f"app/domain/portal/{name} importe {match.group(1)!r} : "
            "le domaine portail doit rester pur (stdlib uniquement)."
        )


def test_portal_use_cases_sans_http_ni_orm():
    """Les cas d'usage portail n'importent ni framework ni objets HTTP."""
    for name, source in _sources(sorted(PORTAL_APPLICATION_DIR.glob("*.py"))).items():
        match = _FORBIDDEN_FRAMEWORK_IMPORT.search(source)
        assert match is None, (
            f"app/application/portal/{name} importe {match.group(1)!r} : "
            "un cas d'usage dépend des ports, jamais du framework (spec §14)."
        )
        for pattern in _FORBIDDEN_USECASE_TOKENS:
            found = pattern.search(source)
            assert found is None, (
                f"app/application/portal/{name} utilise {found.group(0)!r} : "
                "interdit en couche application (spec §14 — DIP)."
            )


def test_portal_use_cases_dependent_des_ports_pas_des_repositories():
    """DIP : la couche application ne référence jamais une implémentation SQL."""
    for name, source in _sources(sorted(PORTAL_APPLICATION_DIR.glob("*.py"))).items():
        for forbidden in ("app.domain.repositories", "app.domain.portal_repositories"):
            assert forbidden not in source, (
                f"app/application/portal/{name} importe une implémentation "
                f"{forbidden}/* : passer par les ports "
                "(app/domain/portal/ports.py) et injecter à la composition (Lot 3/5)."
            )


def test_portal_repositories_n_importent_pas_l_application():
    """Sens unique des dépendances : infrastructure → domaine, jamais → application."""
    for name, source in _sources(PORTAL_REPOSITORY_FILES).items():
        assert "app.application" not in source, (
            f"app/domain/portal_repositories/{name} importe la couche application : "
            "inversion interdite (l'infrastructure ne connaît que le domaine)."
        )
