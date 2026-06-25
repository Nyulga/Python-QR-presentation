"""Enregistrement des polices d'etiquette.

Le gabarit de reference est compose en Arial / Arial-Bold. Pour reproduire ses
metriques sans embarquer une police sous licence, on utilise **Liberation Sans**
(clone metriquement identique a Arial, librement redistribuable). La police est
fournie par le paquet systeme ``fonts-liberation`` dans l'image Docker.

Strategie robuste a tout environnement :
1. Liberation Sans (chemins systeme Linux du conteneur) ;
2. Liberation Sans embarquee dans ``static/labels/fonts/`` si presente ;
3. Arial local (poste de dev Windows) ;
4. repli Helvetica (toujours disponible dans reportlab) si rien n'est trouve.

Le repli garantit que la generation ne casse JAMAIS faute de fichier de police
(tests, dev), au prix d'un rendu legerement different de la reference.
"""

from __future__ import annotations

from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

_BUNDLED_FONT_DIR = Path(__file__).resolve().parent.parent.parent / "static" / "labels" / "fonts"

# Nom logique reportlab -> liste de chemins candidats (ordre de preference).
_REGULAR_CANDIDATES: tuple[str, ...] = (
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    str(_BUNDLED_FONT_DIR / "LiberationSans-Regular.ttf"),
    "C:/Windows/Fonts/arial.ttf",
)
_BOLD_CANDIDATES: tuple[str, ...] = (
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
    str(_BUNDLED_FONT_DIR / "LiberationSans-Bold.ttf"),
    "C:/Windows/Fonts/arialbd.ttf",
)

_REGULAR_NAME = "LabelSans"
_BOLD_NAME = "LabelSans-Bold"
_FALLBACK_REGULAR = "Helvetica"
_FALLBACK_BOLD = "Helvetica-Bold"

# Cache du resultat (l'enregistrement reportlab est idempotent mais inutile a
# repeter a chaque planche).
_resolved: tuple[str, str] | None = None


def _register_first(candidates: tuple[str, ...], logical_name: str, fallback: str) -> str:
    """Enregistre la premiere police existante et renvoie son nom reportlab."""
    if logical_name in pdfmetrics.getRegisteredFontNames():
        return logical_name
    for path in candidates:
        if Path(path).exists():
            try:
                pdfmetrics.registerFont(TTFont(logical_name, path))
                return logical_name
            except Exception:
                # Fichier illisible/corrompu : on continue vers le candidat suivant.
                continue
    return fallback


def label_fonts() -> tuple[str, str]:
    """Renvoie ``(police_reguliere, police_grasse)`` a utiliser pour les etiquettes.

    Resultat memoise. Retombe sur Helvetica/Helvetica-Bold si Liberation/Arial
    sont introuvables.
    """
    global _resolved
    if _resolved is None:
        regular = _register_first(_REGULAR_CANDIDATES, _REGULAR_NAME, _FALLBACK_REGULAR)
        bold = _register_first(_BOLD_CANDIDATES, _BOLD_NAME, _FALLBACK_BOLD)
        _resolved = (regular, bold)
    return _resolved
