"""Pre-déploiement NAS — vérifications locales + génération des commandes.

Lit la config NAS depuis .env.deploy (gitignore) ou variables d'environnement :
  APSYS_NAS_HOST        — IP ou nom d'hôte du NAS
  APSYS_NAS_USER        — utilisateur SSH (défaut : admin)
  APSYS_NAS_DEPLOY_PATH — chemin du repo sur le NAS

Ce script ne se connecte JAMAIS au NAS. Il valide l'état local puis imprime
les commandes à exécuter sur le NAS.

Usage :
    python scripts/deploy_release.py
    # Avec config NAS :
    APSYS_NAS_HOST=192.168.x.x python scripts/deploy_release.py
    # ou : copier .env.deploy.example -> .env.deploy et remplir les valeurs
"""

from __future__ import annotations

import os
import subprocess
import sys
import tomllib
from pathlib import Path

# Force UTF-8 sur Windows (console cp1252 par défaut)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


ROOT = Path(__file__).resolve().parent.parent

_OK = "\033[32m[OK]  \033[0m"
_FAIL = "\033[31m[FAIL]\033[0m"
_WARN = "\033[33m[WARN]\033[0m"
_SKIP = "      "

# Patterns suspects dans les fichiers suivis (hors .example).
# Déclenchent une alerte, pas un blocage — l'humain décide.
_SECRET_PATTERNS = [
    (r"/volume[0-9]+/", "Chemin NAS Synology"),
    (r"192\.168\.\d+\.\d+", "IP LAN privée"),
    (r"10\.\d+\.\d+\.\d+", "IP LAN privée (10.x)"),
    (r"CHANGE.ME", "Marqueur d'exemple non remplacé"),
]


# ---------------------------------------------------------------------------
# Config NAS
# ---------------------------------------------------------------------------


def _read_dotenv(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    if not path.exists():
        return result
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        result[key.strip()] = value.strip().strip('"').strip("'")
    return result


def load_nas_config() -> dict[str, str]:
    env = _read_dotenv(ROOT / ".env.deploy")
    env.update({k: v for k, v in os.environ.items() if k.startswith("APSYS_NAS_")})
    return {
        "host": env.get("APSYS_NAS_HOST", ""),
        "user": env.get("APSYS_NAS_USER", "admin"),
        "path": env.get("APSYS_NAS_DEPLOY_PATH", "/volume1/docker/apsys-qr"),
    }


# ---------------------------------------------------------------------------
# Pré-vols individuels (retournent None si OK, str si erreur)
# ---------------------------------------------------------------------------


def check_git_clean() -> str | None:
    out = subprocess.run(
        ["git", "status", "--porcelain"],
        capture_output=True, text=True, cwd=ROOT,
    ).stdout.strip()
    if out:
        lines = out.splitlines()
        preview = "\n    ".join(lines[:5])
        suffix = f"\n    ... ({len(lines) - 5} autres)" if len(lines) > 5 else ""
        return f"Répertoire non propre :\n    {preview}{suffix}"
    return None


def check_branch() -> tuple[str | None, str]:
    branch = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        capture_output=True, text=True, cwd=ROOT,
    ).stdout.strip()
    if branch != "main":
        return f"Branche '{branch}' — déployer depuis 'main' uniquement.", branch
    return None, branch


def _read_version_pyproject() -> str:
    with open(ROOT / "pyproject.toml", "rb") as f:
        return tomllib.load(f)["project"]["version"]


def _read_version_init() -> str:
    for line in (ROOT / "app" / "__init__.py").read_text(encoding="utf-8").splitlines():
        if line.startswith("__version__"):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def check_version_consistency() -> tuple[str | None, str]:
    try:
        pv = _read_version_pyproject()
        iv = _read_version_init()
    except Exception as exc:
        return f"Impossible de lire les versions : {exc}", "?"
    if pv != iv:
        return f"Versions incohérentes : pyproject={pv}, app/__init__.py={iv}", pv
    return None, pv


def check_changelog(version: str) -> str | None:
    path = ROOT / "CHANGELOG.md"
    if not path.exists():
        return "CHANGELOG.md introuvable."
    if f"## {version}" not in path.read_text(encoding="utf-8"):
        return f"Aucune entrée '## {version}' dans CHANGELOG.md."
    return None


def check_validate_config() -> str | None:
    env_file = ROOT / ".env"
    if not env_file.exists():
        return ".env absent — impossible d'exécuter validate_production_config.py."
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "validate_production_config.py")],
        capture_output=True, text=True, cwd=ROOT,
    )
    if result.returncode != 0:
        stderr = result.stderr.strip()
        return f"validate_production_config.py a échoué :\n    {stderr}"
    return None


def check_no_obvious_secrets() -> list[tuple[str, str]]:
    """Retourne [(pattern_label, fichiers_concernés)] pour chaque pattern suspect."""
    issues: list[tuple[str, str]] = []
    tracked = subprocess.run(
        ["git", "ls-files", "--", "*.py", "*.yml", "*.yaml", "*.toml", "*.md", "*.sh"],
        capture_output=True, text=True, cwd=ROOT,
    ).stdout.splitlines()
    # Exclure les .example (contiennent des placeholders explicites)
    tracked = [f for f in tracked if ".example" not in f]
    if not tracked:
        return issues

    for pattern, label in _SECRET_PATTERNS:
        result = subprocess.run(
            ["git", "grep", "-l", "--perl-regexp", pattern, "--"] + tracked,
            capture_output=True, text=True, cwd=ROOT,
        )
        if result.returncode == 0 and result.stdout.strip():
            files = result.stdout.strip().replace("\n", ", ")
            issues.append((label, files))
    return issues


# ---------------------------------------------------------------------------
# Orchestration pré-vol
# ---------------------------------------------------------------------------


def run_preflight() -> tuple[bool, str]:
    """Exécute tous les pré-vols. Retourne (succès, version)."""
    print("=== Pre-deploiement NAS --- verifications ===\n")

    # Version
    ver_err, version = check_version_consistency()
    print(f"Version : v{version}\n")

    failures = 0

    def _report(label: str, err: str | None) -> None:
        nonlocal failures
        if err:
            print(f"{_FAIL} {label}")
            print(f"{_SKIP}    -> {err}")
            failures += 1
        else:
            print(f"{_OK} {label}")

    # Branche
    branch_err, branch = check_branch()
    _report(f"Branche main (actuelle : {branch})", branch_err)
    # Git propre
    _report("Répertoire git propre (pas de modifs non commitées)", check_git_clean())
    # Versions cohérentes
    _report("Versions cohérentes (pyproject.toml <-> app/__init__.py)", ver_err)
    # CHANGELOG
    if version != "?":
        _report(f"Entrée CHANGELOG v{version}", check_changelog(version))
    # Config de prod
    _report("validate_production_config.py", check_validate_config())

    # Scan secrets (avertissement, pas bloquant)
    print()
    secrets = check_no_obvious_secrets()
    if secrets:
        print(f"{_WARN} Scan secrets — patterns suspects à vérifier :")
        for label, files in secrets:
            print(f"{_SKIP}    /!\\ {label} dans : {files}")
        print(f"{_SKIP}  (Ces patterns peuvent être légitimes — à vérifier manuellement)")
    else:
        print(f"{_OK} Scan secrets — aucun pattern suspect détecté")

    return failures == 0, version


# ---------------------------------------------------------------------------
# Génération des commandes NAS
# ---------------------------------------------------------------------------


def print_deploy_commands(cfg: dict[str, str], version: str) -> None:
    host = cfg["host"] or "<APSYS_NAS_HOST>"
    user = cfg["user"]
    path = cfg["path"]
    ssh = f"ssh {user}@{host}"

    print(f"""
=== Commandes de deploiement v{version} ===
Copier-coller dans un terminal. Adapter si migration de schema requise.

-- Connexion --
  {ssh}
  cd {path}

-- Pull + rebuild --
  git pull origin main
  docker compose down
  docker compose up -d --build

-- Migrations (si alembic/versions/ a change dans ce commit) --
  docker compose run --rm migrate current
  docker compose run --rm migrate upgrade
  docker compose run --rm archive-setup

-- Verification --
  docker compose ps
  docker compose logs --tail 40 apsys-qr
  docker compose logs --tail 20 apsys-backup

-- Health-check --
  curl -sf http://127.0.0.1:8000/health && echo "OK" || echo "ECHEC"
""")

    if not cfg["host"]:
        print(
            f"{_WARN} APSYS_NAS_HOST non configuré — placeholders utilisés.\n"
            f"{_SKIP}  Créer .env.deploy (cf. .env.deploy.example) ou :\n"
            f"{_SKIP}  export APSYS_NAS_HOST=<IP> && python scripts/deploy_release.py\n"
        )


# ---------------------------------------------------------------------------
# Point d'entrée
# ---------------------------------------------------------------------------


def main() -> int:
    cfg = load_nas_config()
    ok, version = run_preflight()

    if not ok:
        print(f"\n{_FAIL} Pre-vol ECHOUE - corriger les erreurs avant de deployer.\n")
        return 1

    print(f"\n{_OK} Pre-vol OK - v{version} prete a deployer.")
    print_deploy_commands(cfg, version)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
