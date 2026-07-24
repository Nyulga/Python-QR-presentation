"""Format du numéro de dossier SAV : ``RMA-AAAA-XXXXXX`` (règles PURES).

Rôle du fichier :
  Composer, valider et relire un numéro de dossier — et NOMMER la clé du
  compteur annuel. Aucune réservation ici : l'attribution effective (verrou
  ``SELECT ... FOR UPDATE``, transaction) est le travail de
  ``DocumentCounterRepository.reserve_next_rma_number``, qui s'appuie sur ces
  règles.

Couche architecturale : domaine PUR — stdlib uniquement (garde-fou AST).
Aucune horloge : l'année est toujours une DONNÉE reçue de l'appelant. C'est ce
qui rend le reset annuel testable sans figer le temps.

Décision PO D5 — RESET ANNUEL : le premier dossier de chaque année repart à
``000001``. Mise en œuvre : une LIGNE DE COMPTEUR PAR ANNÉE (clé ``rma_2026``,
``rma_2027``…), donc le reset est un effet naturel du changement de clé, pas une
remise à zéro à minuit le 31 décembre. Deux dossiers d'années différentes ne se
disputent jamais le même compteur.

Le numéro est attribué par le SERVEUR, immuable, et n'est jamais réutilisé (un
trou après rollback est acceptable — une réutilisation ne l'est jamais).
"""

from __future__ import annotations

import re

from app.domain.rma.errors import InvalidRmaNumberError

# Préfixe visible du numéro. Ne PAS confondre avec la clé de compteur (stockée
# en base, minuscule) : faire évoluer l'un ne doit pas casser l'autre.
RMA_NUMBER_PREFIX = "RMA"

# Largeur MINIMALE du compteur. Au-delà de 999999 le numéro s'élargit
# naturellement (1000000 → ``RMA-2026-1000000``), sans troncature ni
# réinitialisation : mieux vaut un numéro plus long qu'un doublon.
RMA_NUMBER_PADDING = 6

# Année sur 4 chiffres ; compteur sur 6 chiffres MINIMUM (``{6,}``) pour
# accepter l'élargissement. Ancré des deux côtés via ``fullmatch``.
_RMA_NUMBER_RE = re.compile(r"RMA-(\d{4})-(\d{6,})")

# Préfixe des clés de compteur annuelles (table ``document_counters``). Distinct
# des clés du registre ``_DOCUMENT_TYPES`` (``delivery_note``,
# ``manufacturing_sheet``, ``bundle``) : aucun risque de collision.
RMA_COUNTER_KEY_PREFIX = "rma_"


def rma_counter_key(year: int) -> str:
    """Clé de la ligne compteur de l'année ``year`` (ex. ``rma_2026``).

    Une clé par année = reset annuel par construction (décision D5).
    """

    return f"{RMA_COUNTER_KEY_PREFIX}{_valid_year(year)}"


def rma_number_prefix(year: int) -> str:
    """Préfixe commun à tous les numéros d'une année (ex. ``RMA-2026-``).

    Sert au démarrage à froid du compteur (recherche ``LIKE 'RMA-2026-%'``) et
    à tout filtrage par millésime.
    """

    return f"{RMA_NUMBER_PREFIX}-{_valid_year(year)}-"


def format_rma_number(year: int, value: int) -> str:
    """Compose le numéro de dossier de rang ``value`` pour l'année ``year``.

    ``format_rma_number(2026, 123)`` → ``"RMA-2026-000123"`` ;
    ``format_rma_number(2026, 1_000_000)`` → ``"RMA-2026-1000000"`` (élargi).

    Lève ``InvalidRmaNumberError`` si l'année n'a pas 4 chiffres ou si le rang
    est nul/négatif : produire un numéro malformé serait pire que d'échouer.
    """

    if int(value) < 1:
        raise InvalidRmaNumberError(f"Rang de numérotation invalide : {value!r} (≥ 1 attendu).")
    return f"{rma_number_prefix(year)}{int(value):0{RMA_NUMBER_PADDING}d}"


def is_valid_rma_number(number: object) -> bool:
    """Le numéro est-il bien formé ? (jeu de caractères + structure, pas la base)

    Ne vérifie AUCUNE existence : sert à rejeter tôt une saisie ou un paramètre
    de route fantaisiste avant toute requête SQL.
    """

    return bool(_RMA_NUMBER_RE.fullmatch(str(number or "")))


def parse_rma_number(number: object) -> tuple[int, int]:
    """Relit un numéro et renvoie ``(année, rang)``.

    ``parse_rma_number("RMA-2026-000123")`` → ``(2026, 123)``. Lève
    ``InvalidRmaNumberError`` sur toute valeur malformée (jamais de ``None``
    silencieux : un numéro illisible est une anomalie).
    """

    match = _RMA_NUMBER_RE.fullmatch(str(number or ""))
    if match is None:
        raise InvalidRmaNumberError(f"Numéro de dossier malformé : {number!r}.")
    return int(match.group(1)), int(match.group(2))


def extract_number_value(number: object, year: int) -> int | None:
    """Rang d'un numéro s'il appartient bien à l'année ``year``, sinon ``None``.

    Tolérant PAR CONCEPTION : utilisé au démarrage à froid du compteur pour
    balayer les numéros déjà présents en base et en tirer le maximum. Une ligne
    corrompue ou d'une autre année doit être IGNORÉE, pas faire échouer la
    réservation d'un nouveau numéro.
    """

    try:
        parsed_year, value = parse_rma_number(number)
    except InvalidRmaNumberError:
        return None
    return value if parsed_year == _valid_year(year) else None


def _valid_year(year: int) -> int:
    """Année sur 4 chiffres, sinon ``InvalidRmaNumberError``.

    Borne haute et basse volontairement larges (1000-9999) : le but n'est pas de
    juger de la vraisemblance métier d'une année, seulement de garantir que le
    numéro produit reste relisible par ``parse_rma_number``.
    """

    value = int(year)
    if not 1000 <= value <= 9999:
        raise InvalidRmaNumberError(f"Année invalide pour un numéro RMA : {year!r}.")
    return value
