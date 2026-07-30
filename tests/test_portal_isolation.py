"""Garde-fous d'isolation transverses du portail client (spec §15, complément Lot 6).

Complète ``tests/test_portal_architecture.py`` (domaine pur / cas d'usage sans
HTTP-ORM) avec les invariants d'ISOLATION de la mission qui ne portaient pas
sur le domaine/application mais sur la PRÉSENTATION publique :

- l'application publique (``app.public_main`` et tout ce qu'il importe,
  transitivement via ``app/portal_web/``) n'importe JAMAIS la base PRINCIPALE
  (``app.core.database``) ni les routes intranet (``app.web.routes``) ;
- les routes du portail (public ET admin intranet) ne contiennent pas de SQL
  brut — elles délèguent aux repositories/services ;
- toute route ``/client*`` protégée (hors connexion et changement de mot de
  passe temporaire, qui SONT la porte d'entrée) refuse un visiteur sans
  session valide, de façon uniforme.

Vérifications STATIQUES (lecture de sources / imports Python réels — pas de
serveur, pas de base) sauf la dernière section (HTTP, réutilise les fakes du
Lot 3/4).
"""

from __future__ import annotations

import ast
import pathlib
import re

from test_portal_web_auth import do_login, portal_app

APP_DIR = pathlib.Path(__file__).resolve().parents[1] / "app"

# Modules dont l'app publique ne doit JAMAIS dépendre, même transitivement.
_FORBIDDEN_FOR_PUBLIC = ("app.core.database", "app.web.routes")


def _imported_modules(path: pathlib.Path) -> set[str]:
    """Modules importés au NIVEAU MODULE d'un fichier (exécutés à l'import).

    Volontairement limité à ``tree.body`` (pas ``ast.walk``, qui descendrait
    dans les fonctions) : ce dépôt utilise DÉLIBÉRÉMENT des imports DIFFÉRÉS
    (``from app.core.database import SessionLocal`` À L'INTÉRIEUR de
    ``persist_error``/``record_security_event`` dans ``app/core/logging.py``)
    pour que le simple fait d'importer le module de logging — inévitable,
    utilisé partout — n'entraîne PAS l'exécution de code lié à la base
    principale. Seul l'APPEL de ces fonctions le ferait, et ``app.public_main``
    ne les appelle jamais (F3, déjà vérifié par grep dans une mission
    antérieure — cf. PROJECT_MEMORY). Un scan ``ast.walk`` produirait donc un
    faux positif sur ce pattern d'isolation existant et volontaire.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


def _collect_transitive_app_imports(entry: pathlib.Path, seen: set[pathlib.Path] | None = None) -> set[str]:
    """Modules ``app.*`` importés par ``entry``, en suivant les imports internes.

    Se limite volontairement au paquet ``app`` (les dépendances tierces —
    FastAPI, SQLAlchemy — ne sont pas pertinentes ici) et n'ouvre chaque
    fichier qu'une fois (mémoïsation par chemin, évite les cycles infinis).
    """
    seen = seen if seen is not None else set()
    if entry in seen or not entry.is_file():
        return set()
    seen.add(entry)

    modules = _imported_modules(entry)
    app_modules = {m for m in modules if m == "app" or m.startswith("app.")}
    result = set(app_modules)
    for module_name in app_modules:
        parts = module_name.split(".")[1:]
        if not parts:  # "import app" nu : rien à résoudre en fichier
            continue
        # module "app.domain.portal_db" -> fichier app/domain/portal_db.py
        # module "app.domain.portal"    -> paquet app/domain/portal/__init__.py
        relative = pathlib.Path(*parts)
        candidate_file = APP_DIR / relative.with_suffix(".py")
        candidate_pkg = APP_DIR / relative / "__init__.py"
        for candidate in (candidate_file, candidate_pkg):
            if candidate.is_file():
                result |= _collect_transitive_app_imports(candidate, seen)
    return result


def test_public_main_never_imports_main_database_or_intranet_routes():
    """Aucun chemin d'import (direct ou transitif) de app.public_main vers
    la base principale ou les routes intranet — preuve par le CODE, pas par
    supposition (cf. leçon Lot 3 PROJECT_MEMORY : « le code confirme, pas
    l'intuition »)."""
    entry = APP_DIR / "public_main.py"
    imported = _collect_transitive_app_imports(entry)
    for forbidden in _FORBIDDEN_FOR_PUBLIC:
        offenders = {m for m in imported if m == forbidden or m.startswith(forbidden + ".")}
        assert not offenders, (
            f"app.public_main dépend (transitivement) de {forbidden!r} via {offenders} : "
            "l'application publique ne doit jamais toucher la base principale "
            "ni charger les routes intranet."
        )


def test_portal_web_package_never_imports_main_database_or_intranet_routes():
    """Même garde, appliqué directement au paquet app/portal_web (présentation
    publique du portail) : il doit rester isolable même si public_main.py
    changeait sa façon de l'inclure."""
    portal_web_dir = APP_DIR / "portal_web"
    for path in sorted(portal_web_dir.glob("*.py")):
        imported = _collect_transitive_app_imports(path)
        for forbidden in _FORBIDDEN_FOR_PUBLIC:
            offenders = {m for m in imported if m == forbidden or m.startswith(forbidden + ".")}
            assert not offenders, (
                f"app/portal_web/{path.name} dépend de {forbidden!r} via {offenders}."
            )


def test_portal_public_routes_contain_no_raw_sql():
    """Les routes publiques du portail ne SQL-isent jamais directement.

    Détection large mais précise pour ce fichier : ni ``sqlalchemy`` importé,
    ni fonction ``text(`` (marqueur SQL brut utilisé partout ailleurs dans le
    dépôt pour le SQL explicite — cf. app/domain/portal_repositories/portal_*.py).
    """
    source = (APP_DIR / "portal_web" / "routes.py").read_text(encoding="utf-8")
    assert "sqlalchemy" not in source.lower()
    # \b évite le faux positif sur "_base_context(request: Request...)".
    assert re.search(r"\btext\(", source) is None


def test_portal_admin_route_contains_no_raw_sql():
    """Même garde côté intranet : l'admin portail délègue aux repositories
    (SQL brut portail via portal_engine, ORM ``Session`` via get_db — jamais
    de fragment SQL écrit dans la route elle-même)."""
    source = (APP_DIR / "web" / "routes" / "portal_admin.py").read_text(encoding="utf-8")
    assert re.search(r"\btext\(", source) is None


# ---------------------------------------------------------------------------
# Exigence de session — smoke test consolidé sur toutes les routes protégées
# ---------------------------------------------------------------------------

# (méthode, chemin) des routes qui EXIGENT une session valide. Les deux points
# d'entrée volontairement exclus : GET/POST /client/login (porte d'entrée) et
# POST /client/logout (idempotent sans session, testé séparément au Lot 3).
_PROTECTED_ROUTES: tuple[tuple[str, str], ...] = (
    ("GET", "/client"),
    ("POST", "/client/search"),
    ("GET", "/client/assets/00000000-0000-4000-8000-000000000000"),
    ("GET", "/client/password"),
    ("POST", "/client/password"),
    # Canal SAV client (lot S8) : le dépôt d'une demande exige une session
    # portail valide — c'est la décision D9 (canal AUTHENTIFIÉ, pas de
    # formulaire public anonyme).
    ("GET", "/client/sav"),
    ("POST", "/client/sav"),
)


def test_toutes_les_routes_protegees_refusent_un_visiteur_sans_session():
    """Régression consolidée : un visiteur sans cookie reçoit 303 → /client/login
    sur CHAQUE route protégée listée — si une future route oublie sa garde de
    session, ce test casse sans qu'il faille l'écrire route par route."""
    with portal_app() as (_env, client):
        for method, path in _PROTECTED_ROUTES:
            response = (
                client.get(path, follow_redirects=False)
                if method == "GET"
                else client.post(path, data={"csrf_token": ""}, follow_redirects=False)
            )
            assert response.status_code == 303, f"{method} {path} : attendu 303, reçu {response.status_code}"
            assert response.headers["location"] == "/client/login", f"{method} {path} : mauvaise cible"


def test_toutes_les_routes_protegees_acceptent_une_session_valide():
    """Contre-épreuve : les mêmes routes ne renvoient PAS 303→login une fois
    connecté (preuve que le test précédent teste bien la garde de session, pas
    autre chose comme une 404 générale)."""
    with portal_app() as (_env, client):
        do_login(client)
        for method, path in _PROTECTED_ROUTES:
            response = (
                client.get(path, follow_redirects=False)
                if method == "GET"
                else client.post(path, data={"csrf_token": "quelconque"}, follow_redirects=False)
            )
            still_redirected_to_login = (
                response.status_code == 303
                and response.headers.get("location") == "/client/login"
            )
            assert not still_redirected_to_login, f"{method} {path} : redirigé vers login malgré une session valide"
