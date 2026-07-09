"""Sentinelle d'architecture : zéro décision transactionnelle en présentation.

Rôle du fichier :
    Verrou de la campagne « vague 3 ». SKILL §10/§15 interdit à une route
    (couche PRÉSENTATION) de piloter elle-même ``commit()`` / ``rollback()`` :
    la transaction appartient à la couche APPLICATION (``app/application/`` via
    ``app/core/uow.transaction``).

Couche architecturale : test (garde-fou CI transverse).
Module métier concerné : architecture (frontière présentation ↔ application).

Fonctionnement :
    On compte les appels ``.commit(`` / ``.rollback(`` sous ``app/web/routes``
    et ``app/api/routes`` et on les compare à une ALLOWLIST EXACTE (fichier →
    nombre de commit/rollback tolérés). Toute variation — hausse COMME baisse —
    fait échouer le test et force une mise à jour CONSCIENTE de l'allowlist.

⚠️ Cette liste ne peut que DÉCROÎTRE, cible = ∅ (dict vide). Quand un lot
déplace une transaction vers un cas d'usage application, on RETIRE (ou on
décrémente) l'entrée correspondante ici ; on n'en ajoute JAMAIS. Une hausse
signale une régression architecturale (transaction réintroduite en route).

Effets de bord : aucun (lecture statique des fichiers source).
"""

from __future__ import annotations

import re
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1] / "app"

# Répertoires de la couche présentation surveillés par la sentinelle.
ROUTE_DIRS = (APP_DIR / "web" / "routes", APP_DIR / "api" / "routes")

# Détection des décisions transactionnelles : ``db.commit()``, ``session.rollback()``…
_COMMIT_RE = re.compile(r"\.commit\s*\(")
_ROLLBACK_RE = re.compile(r"\.rollback\s*\(")

# ALLOWLIST de la vague 3 (base origin/main @ 61aa9be, v2.65.0).
# Chemins relatifs à la racine du dépôt, en POSIX. Valeurs = (commit, rollback).
# Cette liste ne peut que décroître ; cible finale = {} (∅).
# Départ : 21 commit / 4 rollback. Historique de décroissance :
#   - Lot 2 : product.py (4→0) + users.py (2→0) retirés → 15 commit / 4 rollback.
#   - Lot 3 : mobile/manufacturing.py (3c/1r) + mobile/logistique.py (1c/2r) retirés
#             → 11 commit / 1 rollback.
#   - Lot 4 : api/routes/serial.py (3c/1r) retiré → 8 commit / 0 rollback.
#   - Lot 5 : api/routes/quality.py (1c) + web quality.py (3c) + settings.py (2c)
#             + admin.py (2c) retirés → 0 commit / 0 rollback. CIBLE ∅ ATTEINTE.
# Toute réapparition d'un commit()/rollback() en présentation fait échouer ce test.
ALLOWLIST: dict[str, tuple[int, int]] = {}


def _scan_transactions() -> dict[str, tuple[int, int]]:
    """Compte les (commit, rollback) par fichier de route.

    Retour : dict chemin-relatif-POSIX → (nb commit, nb rollback), limité aux
    fichiers présentant au moins une occurrence (les fichiers propres sont
    omis, comme l'allowlist cible qui les retire).
    """
    repo_root = APP_DIR.parent
    observed: dict[str, tuple[int, int]] = {}
    for route_dir in ROUTE_DIRS:
        for path in sorted(route_dir.rglob("*.py")):
            source = path.read_text(encoding="utf-8")
            commits = len(_COMMIT_RE.findall(source))
            rollbacks = len(_ROLLBACK_RE.findall(source))
            if commits or rollbacks:
                rel = path.relative_to(repo_root).as_posix()
                observed[rel] = (commits, rollbacks)
    return observed


def test_zero_transaction_en_presentation():
    """L'observé doit correspondre EXACTEMENT à l'allowlist (hausse ou baisse interdite)."""
    observed = _scan_transactions()

    surplus = {f: observed[f] for f in observed.keys() - ALLOWLIST.keys()}
    manquants = {f: ALLOWLIST[f] for f in ALLOWLIST.keys() - observed.keys()}
    differents = {
        f: {"attendu": ALLOWLIST[f], "observé": observed[f]}
        for f in observed.keys() & ALLOWLIST.keys()
        if observed[f] != ALLOWLIST[f]
    }

    messages: list[str] = []
    if surplus:
        messages.append(
            "RÉGRESSION — transaction (re)introduite en présentation dans un fichier "
            f"non listé : {surplus}. Une route ne doit JAMAIS commit()/rollback() "
            "(SKILL §10/§15) : déplace la transaction dans un cas d'usage "
            "app/application/ via core/uow.transaction."
        )
    if differents:
        messages.append(
            "ÉCART de compte commit/rollback : "
            f"{differents}. Si tu as SUPPRIMÉ des transactions (progrès attendu), "
            "décrémente/retire l'entrée dans ALLOWLIST. Si le compte a AUGMENTÉ, "
            "c'est une régression à corriger."
        )
    if manquants:
        messages.append(
            "PROGRÈS à entériner — ces fichiers n'ont plus la transaction attendue : "
            f"{manquants}. Retire-les (ou décrémente) de l'ALLOWLIST pour verrouiller "
            "l'acquis (la liste ne peut que décroître, cible ∅)."
        )

    assert not messages, "\n".join(messages)
