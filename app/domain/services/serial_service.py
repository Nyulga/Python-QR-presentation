"""Service des numeros de serie : lien QR et generation de plages."""

from __future__ import annotations

import re
import string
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

# --- Prefixe par defaut de la generation automatique ------------------------
# Sans prefixe saisi, la generation produisait jusqu'ici des nombres NUS a 7
# chiffres (``0000001``). C'est la forme la plus exposee : elle n'a aucune
# signature, et c'est exactement le format des numeros de cellules LED du parc
# historique. La generation automatique porte donc desormais un prefixe.
#
# ``IN-`` a ete retenu pour une raison structurelle : aucun numero du parc
# historique ne contient de tiret APRES une lettre (les series historiques a
# initiale alphabetique n'ont pas de tiret ; la seule forme a tiret commence par
# des chiffres). Une serie qui commence par une lettre ET contient un tiret est
# donc disjointe du parc historique par construction, sans qu'aucune liste n'ait
# a etre maintenue.
DEFAULT_SERIAL_PREFIX: str = "IN-"
# 6 chiffres -> ``IN-000001`` = 9 caracteres, soit un cran sous le plafond de 10
# (la police de l'etiquette n'a pas besoin de se reduire) et 999 999 numeros.
DEFAULT_SERIAL_WIDTH: int = 6

# --- Planchers des prefixes du parc historique ------------------------------
# Le parc historique (classeurs Excel, pas encore importes) occupe des prefixes
# que le generateur ne voit PAS : la detection de doublon ne compare qu'a la
# base courante. Generer ``A000123`` aujourd'hui produirait donc un doublon
# silencieux, revele seulement au moment de l'import.
#
# On ne stocke ni les numeros historiques, ni leur maximum : on reserve a l'app
# un BLOC HAUT que les compteurs historiques n'atteindront pas. Le parc travaille
# en blocs de 100 000 (bloc 0 puis bloc 1) et totalise ~37 000 series en dix ans ;
# le bloc 9 lui est hors de portee. Consequence importante : cette table est
# FIGEE — un maximum se perime a chaque ligne saisie dans un classeur, un
# plancher non.
_LEGACY_LETTER_WIDTH: int = 6
_LEGACY_LETTER_FLOOR: int = 900_001

# prefixe -> (largeur du numero, premier numero que l'app peut attribuer)
LEGACY_SERIAL_FLOORS: dict[str, tuple[int, int]] = {
    # 1 lettre + 6 chiffres : une lettre par reference produit, les 26 servies.
    **{letter: (_LEGACY_LETTER_WIDTH, _LEGACY_LETTER_FLOOR) for letter in string.ascii_uppercase},
    "AA": (5, 90_001),  # Muza, compteur unique partage
    "PE": (4, 9_001),  # EVE, plateau de charge
    "030-": (4, 9_001),  # EVE, base lampe
}

# Prefixes dont la largeur et le premier numero sont IMPOSES : le prefixe par
# defaut (schema cible) et ceux du parc historique (planchers ci-dessus). Tout
# autre prefixe garde le comportement d'origine (largeur preferee de l'appelant,
# depart a 1).
_IMPOSED_SERIAL_SCHEMES: dict[str, tuple[int, int]] = {
    DEFAULT_SERIAL_PREFIX: (DEFAULT_SERIAL_WIDTH, 1),
    **LEGACY_SERIAL_FLOORS,
}


def legacy_floor_error(prefix: str) -> str:
    """Message de refus quand un depart saisi tombe sous le plancher historique."""

    width, floor = LEGACY_SERIAL_FLOORS[prefix]
    first = f"{prefix}{str(floor).zfill(width)}"
    return (
        f"Préfixe « {prefix} » réservé au parc historique (numéros de série non "
        f"encore importés) : la génération démarre à {first}."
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
    def imposed_scheme(cls, prefix: str) -> tuple[int, int] | None:
        """``(largeur, premier numero)`` impose pour ce prefixe, sinon ``None``.

        Couvre le prefixe par defaut (``IN-``) et les prefixes du parc historique.
        """
        return _IMPOSED_SERIAL_SCHEMES.get(normalize_serial(prefix))

    @classmethod
    def start_below_legacy_floor(cls, prefix: str, start_raw: str) -> int | None:
        """Le depart saisi tombe-t-il sous le plancher du parc historique ?

        Retourne le plancher viole, ou ``None`` si le depart est acceptable.

        Le controle est volontairement NUMERIQUE et non « la serie existe-t-elle
        deja » : les numeros historiques ne sont pas en base, et leurs compteurs
        Excel continuent d'avancer. Refuser tout depart sous le plancher est donc
        la seule regle qui reste vraie demain.

        Effet de bord assume : ``A0000001`` (7 chiffres, valeur 1) est refuse bien
        qu'il n'entre en collision avec aucune serie historique a 6 chiffres. On
        preserve ainsi l'operateur d'un couple de series qui ne different que par
        un zero — indiscernables sur une etiquette et au telephone.
        """
        scheme = LEGACY_SERIAL_FLOORS.get(normalize_serial(prefix))
        if scheme is None:
            return None
        _, floor = scheme
        try:
            start_static, start, _ = cls.split_start(start_raw)
        except ValueError:
            return None  # depart invalide : deja refuse par l'appelant
        if start_static:
            # ``A`` + ``X000001`` -> ``AX000001`` : hors du plan d'allocation
            # historique (qui n'a que des chiffres apres la lettre).
            return None
        return floor if start < floor else None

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
        # Prefixe a schema impose (``IN-`` ou parc historique) : la largeur et le
        # premier numero viennent du schema, pas de l'appelant. Sans ce passage,
        # la largeur preferee de 7 s'appliquerait a ``IN-`` -> ``IN-0000001``, et
        # a ``A`` -> ``A0000001`` : deux formats sous un meme prefixe, que le
        # calcul du prochain numero ci-dessous ne sait pas rapprocher (il ne
        # retient que les series de la largeur courante).
        #
        # Ecarte quand une partie statique est fournie : le schema porte sur
        # ``prefixe + numero``, pas sur une variante ``prefixe + statique + numero``.
        if not start_static:
            scheme = self.imposed_scheme(prefix)
            if scheme is not None:
                preferred_width, default_start = scheme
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
