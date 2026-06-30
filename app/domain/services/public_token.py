"""Jetons opaques publics des fiches QR (audit LOT 4 — anti-énumération).

Rôle du fichier : produire et valider le **jeton opaque** qui remplace le numéro
de série dans les liens QR publics, et construire l'URL publique correspondante.

Couche architecturale : domaine (règle métier pure, sans I/O ni framework).
Module métier concerné : numéros de série / catalogue public.

Pourquoi ce module existe (raison métier) :
  Les anciennes URL QR encodaient le numéro de série en clair
  (``.../product?sn=AA0002``) : un tiers pouvait incrémenter le numéro et
  énumérer tout le catalogue public. Le jeton opaque (aléatoire, non devinable)
  coupe cette énumération : posséder un lien ne permet pas de deviner les autres.

Le numéro de série reste imprimé en clair sur l'étiquette et affiché sur la
fiche ; il n'est simplement plus la **clé d'accès** dans l'URL publique.
"""

from __future__ import annotations

import re
import secrets

# Jeton URL-safe (base64url : lettres, chiffres, ``-`` et ``_``). 10 octets
# d'entropie → ~14 caractères, ~80 bits : non devinable, et assez court pour ne
# pas densifier le QR (cf. app/domain/labels/qr.py : validate_module_size).
_TOKEN_NBYTES = 10

# Garde-fou de format pour les entrées non fiables (paramètre de route public).
# On reste tolérant sur la longueur (base64url de 8 à 64 caractères) mais strict
# sur le jeu de caractères, pour rejeter tôt toute valeur fantaisiste.
_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")

# Modèle d'URL publique par défaut, à jetons opaques. ``{public_token}`` remplace
# l'ancien ``{serial_url}``. Le domaine public ``{mirror_base_url}`` reste
# configurable (ex. https://sav.votre-domaine.fr).
DEFAULT_PUBLIC_TOKEN_TEMPLATE = "{mirror_base_url}/p/{public_token}"


def generate_public_token() -> str:
    """Retourne un nouveau jeton opaque aléatoire (URL-safe, ~80 bits).

    Effet de bord : aucun (pas de persistance ici). L'unicité est garantie par
    la contrainte UNIQUE en base ; une collision sur 80 bits est négligeable.
    """
    return secrets.token_urlsafe(_TOKEN_NBYTES)


def is_valid_public_token(token: str) -> bool:
    """Valide le format d'un jeton reçu d'une source non fiable (route publique).

    Ne vérifie PAS l'existence en base : seulement le jeu de caractères et la
    longueur, pour rejeter tôt une entrée malformée avant toute requête SQL.
    """
    return bool(_TOKEN_RE.fullmatch(str(token or "")))


def build_public_token_url(
    public_token: str,
    base_url: str,
    template: str,
    *,
    mirror_base_url: str = "",
) -> str:
    """Construit le lien QR public à partir du **jeton opaque** (jamais du serial).

    Paramètres importants :
      - ``public_token`` : jeton opaque de la fiche (clé d'accès publique) ;
      - ``template`` : modèle configurable, doit contenir ``{public_token}`` ;
      - ``mirror_base_url`` : domaine public (ex. https://sav.votre-domaine.fr).

    Retour : URL publique. En cas de modèle invalide, repli sur
    ``{mirror_base_url}/p/{public_token}`` pour ne jamais produire de lien cassé.
    """
    clean_token = str(public_token or "").strip()
    clean_base_url = str(base_url or "").rstrip("/")
    clean_mirror_base_url = str(mirror_base_url or "").rstrip("/")
    clean_template = (template or DEFAULT_PUBLIC_TOKEN_TEMPLATE).strip()
    values = {
        "base_url": clean_base_url,
        "mirror_base_url": clean_mirror_base_url,
        "public_token": clean_token,
    }
    try:
        return clean_template.format_map(values)
    except (KeyError, ValueError):
        return DEFAULT_PUBLIC_TOKEN_TEMPLATE.format_map(values)
