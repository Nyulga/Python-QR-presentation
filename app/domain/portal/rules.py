"""Règles pures du domaine portail : normalisation, tokens, empreintes, constantes.

Couche : domaine pur (stdlib uniquement). Toutes les fonctions sont
déterministes ou n'utilisent que ``secrets`` (générateurs) — aucune E/S,
aucun framework, aucune base de données.

Convention temporelle : ``utc_now()`` renvoie un ``datetime`` **UTC naïf**.
Toute la logique temporelle du portail (verrouillage, expiration, inactivité)
compare exclusivement des valeurs produites par cette fonction — jamais les
défauts ``CURRENT_TIMESTAMP`` du serveur MariaDB (fuseau conteneur), qui
restent purement informatifs.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import string
import uuid
from datetime import UTC, datetime

# --- Constantes de statut / type (valeurs stockées en base) -----------------

ORGANIZATION_STATUS_ACTIVE = "active"
ORGANIZATION_STATUS_DISABLED = "disabled"

ACCOUNT_STATUS_ACTIVE = "active"
ACCOUNT_STATUS_DISABLED = "disabled"
# « locked » = verrouillage administratif MANUEL (réservé, non posé par la V1).
# Le verrouillage anti-bruteforce TEMPORAIRE passe par ``locked_until`` (auto-
# expirant), pas par ce statut. Tout statut != active refuse la connexion.
ACCOUNT_STATUS_LOCKED = "locked"

ASSET_TYPE_PRODUCT = "product"
ASSET_TYPE_BUNDLE = "bundle"
ASSET_TYPES: tuple[str, ...] = (ASSET_TYPE_PRODUCT, ASSET_TYPE_BUNDLE)

# --- Vocabulaire d'audit portail (event_type de ``portal_audit_logs``) ------
# Les actions d'administration ont EN PLUS un écho dans le journal interne
# intranet (arbitrage A4) sous les noms ``portal_*`` de la spec §13.

EVENT_LOGIN = "login"
EVENT_LOGOUT = "logout"
EVENT_SEARCH = "search"
EVENT_ASSET_VIEW = "asset_view"
EVENT_PASSWORD_CHANGE = "password_change"
EVENT_PASSWORD_RESET = "password_reset"
EVENT_ACCOUNT_CREATED = "account_created"
EVENT_ACCOUNT_STATUS = "account_status"
EVENT_ORGANIZATION_CREATED = "organization_created"
EVENT_ORGANIZATION_STATUS = "organization_status"
EVENT_ASSET_GRANTED = "asset_granted"
EVENT_ASSET_REVOKED = "asset_revoked"
# Droit posé AUTOMATIQUEMENT par la synchro miroir (rattachement entreprise ↔
# nom de fiche client, mission « rattachement portail »). Distinct de
# ``asset_granted`` (attribution MANUELLE intranet) pour tracer la provenance.
EVENT_ASSET_AUTO_GRANTED = "asset_access.auto_granted"
# Auto-grant NON posé car le nom de fiche client est rattaché à ≥ 2 entreprises
# ACTIVES (rattachement ambigu) : aucun droit posé pour ce client au run, une
# décision admin explicite est requise (attribution manuelle ou détachement du
# rattachement en trop). Tracé UNE fois par client ambigu par run (jamais par
# série — l'audit ne doit pas être inondé).
EVENT_ASSET_AUTO_GRANT_AMBIGUOUS = "asset_access.auto_grant_ambiguous"
# Rattachement entreprise ↔ nom de fiche client (écran intranet, Lot 2) —
# distinct de l'auto-grant lui-même : ceci trace la DÉCISION du superadmin,
# l'auto-grant tracera les droits qu'elle produit à la synchro suivante.
EVENT_CLIENT_MAPPING_ADDED = "client_mapping.added"
EVENT_CLIENT_MAPPING_REMOVED = "client_mapping.removed"
# Canal SAV client (lot S8). ``sav_request.submitted`` = dépôt accepté ;
# ``sav_request.denied`` = refus (produit non rattaché, quota, photo invalide) —
# jamais le motif détaillé côté client, seulement dans l'audit.
EVENT_SAV_REQUEST_SUBMITTED = "sav_request.submitted"
EVENT_SAV_REQUEST_DENIED = "sav_request.denied"

OUTCOME_SUCCESS = "success"
OUTCOME_DENIED = "denied"

# --- Canal SAV client : états de RELÈVE (colonne ``collect_state``) ---------
# ⛔ D9 : ce vocabulaire décrit UNIQUEMENT le transit portail → intranet. Il ne
# décrit AUCUN avancement métier (pas de « en cours », pas de « réparé ») : le
# cycle de vie d'un dossier SAV commence à la conversion, décidée par un humain.
COLLECT_STATE_PENDING = "pending"
COLLECT_STATE_COLLECTED = "collected"
COLLECT_STATES: tuple[str, ...] = (COLLECT_STATE_PENDING, COLLECT_STATE_COLLECTED)

# Nom de fichier fourni par un TIERS : on ne garde que la feuille du chemin
# (``/`` comme ``\``, pour ne pas dépendre de l'OS) et un jeu de caractères
# borné. Le contenu vivant en base, aucune traversée de répertoire n'est
# possible par construction ; ce nettoyage protège les usages d'AFFICHAGE et
# d'en-tête ``Content-Disposition`` (injection de CR/LF, guillemets, ``..``).
_UNSAFE_FILENAME_CHARS = re.compile(r"[^A-Za-z0-9._-]+")

# Coordonnées de contact d'une demande SAV client. MÊMES expressions que le
# formulaire historique ``app/web/routes/sav.py`` (RFC 5321 pratique) : la
# demande sera recopiée telle quelle dans ``demandes_sav``, elle doit donc
# passer les mêmes contrôles — sinon le portail accepterait une saisie que
# l'intranet refuse.
_CONTACT_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")
_CONTACT_PHONE_RE = re.compile(r"[0-9 +().\-]{0,50}")


def is_valid_contact_email(value: str) -> bool:
    """Adresse de contact acceptable pour une demande SAV (déjà trimée)."""

    return bool(_CONTACT_EMAIL_RE.fullmatch(value))


def is_valid_contact_phone(value: str) -> bool:
    """Téléphone de contact acceptable (vide = accepté, la colonne est nullable)."""

    return bool(_CONTACT_PHONE_RE.fullmatch(value))


def sanitize_upload_filename(raw: object, *, max_length: int = 200) -> str | None:
    """Nom de fichier ASSAINI, ou ``None`` s'il ne reste rien d'exploitable.

    Même règle que ``app.application.rma.attachments._clean_filename`` (dossiers
    SAV) : chemin retiré, caractères hors ``[A-Za-z0-9._-]`` remplacés par un
    tiret, tirets de bord retirés, longueur bornée. Le nom nettoyé n'est JAMAIS
    réutilisé tel quel comme chemin — il ne sert qu'à l'affichage et à
    ``filename*=UTF-8''…`` (lui-même ré-encodé par ``quote``).
    """

    leaf = str(raw or "").split("/")[-1].split("\\")[-1].strip()
    cleaned = _UNSAFE_FILENAME_CHARS.sub("-", leaf).strip("-.")
    return cleaned[:max_length] or None

# Identifiant client : minuscules/chiffres + . _ - , 3 à 100 caractères,
# commence par un alphanumérique. Normalisé AVANT validation.
_USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,99}$")


def utc_now() -> datetime:
    """Horloge du portail : UTC **naïf** (convention unique du module)."""

    return datetime.now(UTC).replace(tzinfo=None)


def normalize_username(raw: object) -> str:
    """Normalise un identifiant client : trim + minuscules (arbitrage A12)."""

    return str(raw or "").strip().lower()


def is_valid_username(username_normalized: str) -> bool:
    """Un identifiant DÉJÀ normalisé est-il acceptable à la création ?"""

    return bool(_USERNAME_RE.fullmatch(username_normalized))


def generate_opaque_id() -> str:
    """Identifiant opaque non séquentiel (UUID4) — ``public_key``/``portal_asset_id``.

    Jamais dérivé de la série ni d'un compteur : un identifiant exposé dans une
    URL du portail ne doit rien révéler ni permettre l'énumération.
    """

    return str(uuid.uuid4())


def generate_session_token() -> str:
    """Token de session aléatoire (256 bits) porté par le cookie — jamais stocké."""

    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    """Empreinte SHA-256 (64 hex) du token — seule forme stockée en base.

    Pas de poivre nécessaire : le token est déjà un aléa de 256 bits, non
    devinable ; le hash ne sert qu'à rendre un dump de base inexploitable.
    """

    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_fingerprint(value: str | None, pepper: str) -> str | None:
    """Empreinte HMAC-SHA-256 (64 hex) d'une donnée client (IP, user-agent).

    Poivrée par ``pepper`` (secret applicatif) : contrairement au token de
    session, une IP est énumérable — un simple SHA-256 serait réversible par
    force brute. ``None``/vide → ``None`` (colonne nullable).
    """

    cleaned = str(value or "").strip()
    if not cleaned:
        return None
    return hmac.new(pepper.encode("utf-8"), cleaned.encode("utf-8"), hashlib.sha256).hexdigest()


def mask_serial(normalized_serial: str) -> str:
    """Version MASQUÉE d'un numéro de série pour l'audit (spec §6.1).

    Jamais la série complète dans les journaux d'échec : on garde de quoi
    investiguer (préfixe/suffixe) sans permettre l'énumération.
    """

    serial = str(normalized_serial or "")
    if len(serial) <= 4:
        return "***"
    return f"{serial[:2]}***{serial[-2:]}"


def generate_temporary_password(length: int = 16) -> str:
    """Mot de passe temporaire aléatoire, conforme à la politique (12+ / 4 classes).

    Généré UNIQUEMENT par l'administration interne (spec §10.1), affiché une
    seule fois, jamais journalisé. Chaque classe (majuscule, minuscule,
    chiffre, symbole) est garantie puis le tout est mélangé cryptographiquement.
    """

    if length < 12:
        raise ValueError("Un mot de passe temporaire fait au moins 12 caractères.")
    symbols = "!#$%*+-=?@_"
    pools = (string.ascii_uppercase, string.ascii_lowercase, string.digits, symbols)
    chars = [secrets.choice(pool) for pool in pools]
    alphabet = "".join(pools)
    chars += [secrets.choice(alphabet) for _ in range(length - len(chars))]
    # Mélange de Fisher-Yates alimenté par ``secrets`` (pas ``random.shuffle``,
    # non cryptographique) : la position des classes garanties reste imprévisible.
    for i in range(len(chars) - 1, 0, -1):
        j = secrets.randbelow(i + 1)
        chars[i], chars[j] = chars[j], chars[i]
    return "".join(chars)
