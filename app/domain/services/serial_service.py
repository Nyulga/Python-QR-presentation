"""Service des numeros de serie : lien QR et generation de plages."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

from app.core.security import normalize_serial
from app.domain.repositories import (
    AbstractProductRepository,
)

# --- Plafond de generation (lot R2, decision PO 2026-07-23) -----------------
# Une serie plus longue ne tient plus lisiblement sur l'etiquette Avery L6008 :
# le rendu reduit la police pour ne jamais mordre sur le QR (cf.
# ``app.domain.labels.renderer.fit_font_size``), donc au-dela de ce plafond le
# texte imprime devient trop petit a lire. On BLOQUE donc a la source, cote
# generation, plutot que de degrader l'etiquette.
#
# Ce plafond s'applique a la LONGUEUR TOTALE (prefixe + separateur + partie
# statique + chiffres) et UNIQUEMENT aux generations NOUVELLES : les series
# deja en base ne sont pas touchees (la reduction automatique de police reste
# leur filet de securite).
MAX_SERIAL_LENGTH: int = 10

# Message unique, partage par le canal web ET le canal mobile (texte valide au
# brief R2, accentue : il est lu tel quel par l'utilisateur, contrairement aux
# messages ASCII historiques de ce module).
SERIAL_LENGTH_ERROR: str = (
    f"Série limitée à {MAX_SERIAL_LENGTH} caractères pour rester lisible sur "
    "l'étiquette — réduisez le préfixe ou le numéro de départ"
)


def build_serial_url(
    serial: str,
    base_url: str,
    template: str,
    *,
    mirror_base_url: str = "",
) -> str:
    """Construit le lien QR sans executer de contenu utilisateur."""

    clean_serial = normalize_serial(serial)
    clean_base_url = str(base_url or "").rstrip("/")
    clean_mirror_base_url = str(mirror_base_url or "").rstrip("/")
    clean_template = (template or "{mirror_base_url}/product?sn={serial_url}").strip()
    values = {
        "base_url": clean_base_url,
        "mirror_base_url": clean_mirror_base_url,
        "serial": clean_serial,
        "serial_url": quote(clean_serial),
    }
    try:
        return clean_template.format_map(values)
    except (KeyError, ValueError):
        return "{mirror_base_url}/product?sn={serial_url}".format_map(values)


class SerialService:
    """Generation deterministe des numeros de serie QR."""

    START_RE = re.compile(r"^(?P<static>[A-Z0-9_-]*?)(?P<number>\d+)$")
    # Alias de la constante de module (lecture globale au moment de la
    # construction de la classe) : permet ``SerialService.MAX_SERIAL_LENGTH``
    # sans dupliquer la valeur.
    MAX_SERIAL_LENGTH: int = MAX_SERIAL_LENGTH

    def __init__(self, products: AbstractProductRepository) -> None:
        self.products = products

    @classmethod
    def available_number_width(
        cls, prefix: str, separator: str, start_static: str = ""
    ) -> int:
        """Nombre de chiffres encore disponibles sous le plafond (lot R2).

        Peut etre <= 0 : un prefixe qui consomme deja tout le plafond ne laisse
        aucune place a la partie numerique => la generation doit etre refusee
        (cf. ``SERIAL_LENGTH_ERROR``), jamais silencieusement tronquee.
        """
        return cls.MAX_SERIAL_LENGTH - len(prefix) - len(separator) - len(start_static)

    @classmethod
    def range_exceeds_max_length(
        cls, prefix: str, separator: str, start_raw: str, quantity: int
    ) -> bool:
        """La plage demandee produirait-elle une serie trop longue ? (lot R2)

        Verifie la serie la PLUS LONGUE de la plage, pas seulement la premiere :
        un depart ``999999`` (6 chiffres) suivi de 2 numeros passe a ``1000000``
        (7 chiffres) en cours de route. Le refus est donc prononce AVANT toute
        insertion — aucune generation partielle, aucune serie a 11 caracteres.

        ``ValueError`` si ``start_raw`` n'est pas un depart valide (l'appelant a
        deja valide via ``split_start``).
        """
        start_static, start, width = cls.split_start(start_raw)
        last = start + max(int(quantity), 1) - 1
        longest_number = max(width, len(str(last)))
        total = len(prefix) + len(separator) + len(start_static) + longest_number
        return total > cls.MAX_SERIAL_LENGTH

    @classmethod
    def split_start(cls, start_raw: str) -> tuple[str, int, int]:
        value = normalize_serial(start_raw)
        match = cls.START_RE.fullmatch(value)
        if not match:
            raise ValueError("serial start must end with digits")

        number_raw = match.group("number")
        number = int(number_raw)
        if number < 1:
            raise ValueError("serial start must be greater than zero")

        return match.group("static"), number, len(number_raw)

    def next_parts(
        self,
        prefix: str,
        separator: str,
        preferred_width: int = 7,
        default_start: int = 1,
        start_static: str = "",
    ) -> dict[str, Any]:
        maximum = 0
        start_static = normalize_serial(start_static)
        # Plafond lot R2 : la largeur par defaut se REDUIT automatiquement selon
        # ce que consomment le prefixe, le separateur et la partie statique
        # (prefixe de 3 -> 7 chiffres, de 4 -> 6 chiffres...). Le plancher a 1
        # n'est qu'un garde-fou de calcul : le refus explicite d'un prefixe qui
        # ne laisse aucune place appartient a l'appelant (cf.
        # ``available_number_width`` / ``SERIAL_LENGTH_ERROR``).
        width = max(
            1,
            min(preferred_width, self.available_number_width(prefix, separator, start_static)),
        )
        serial_prefix = f"{prefix}{separator}{start_static}"

        for serial in self.products.serials_by_prefix(serial_prefix):
            number = serial[len(serial_prefix) :]
            same_format = len(number) == width
            overflow_format = len(number) > width and not number.startswith("0")
            if number.isdigit() and (same_format or overflow_format):
                maximum = max(maximum, int(number))

        next_number = max(maximum + 1, default_start)
        number_raw = str(next_number).zfill(width)
        raw = f"{start_static}{number_raw}"
        return {
            "number": next_number,
            "width": len(number_raw),
            "raw": raw,
            "preview": f"{prefix}{separator}{raw}",
            "start_static": start_static,
        }

    def build_range(self, prefix: str, separator: str, start_raw: str, quantity: int) -> list[str]:
        start_static, start, width = self.split_start(start_raw)
        return [
            f"{prefix}{separator}{start_static}{str(start + index).zfill(width)}"
            for index in range(quantity)
        ]
