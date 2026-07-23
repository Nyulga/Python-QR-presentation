"""Code de vérification public d'un numéro de série (recherche publique R1).

Rôle du fichier : dériver et vérifier le **code de vérification court** imprimé
sur l'étiquette, qui accompagne le numéro de série sur la page de recherche
publique (accueil du site public). Ce code est une 2ᵉ preuve de possession
(l'équivalent du scan QR) : les séries étant SÉQUENTIELLES, une recherche
« série nue » serait énumérable — le code coupe l'énumération sans exiger de
compte ni de scan.

Couche architecturale : domaine pur (règle métier, stdlib uniquement — aucune
E/S, aucun framework, aucune base). Testable sans HTTP, partagé par l'app
INTRANET (affichage du code sur la fiche interne) ET l'app PUBLIQUE (vérif du
code saisi) : les deux calculent EXACTEMENT le même code à partir du même
``pepper`` — cf. ``app.domain.portal.rules.hash_fingerprint`` pour l'usage
pepper existant.

Mécanisme (décision technique arbitrée coordination — zéro migration, zéro
colonne) :
  ``code = base32_custom(HMAC-SHA256(pepper, normalize_serial(serial)))[:6]``

  - HMAC-SHA-256 poivré par un secret applicatif (``APSYS_PUBLIC_CODE_PEPPER``) :
    la série seule est devinable, un simple hash serait réversible ; le pepper
    rend le code non forgeable sans le secret.
  - 6 caractères pris dans un alphabet de 32 signes SANS ambiguïté visuelle
    (ni ``O``/``0`` ni ``I``/``1``) → 32⁶ ≈ 1,07 milliard de combinaisons :
    avec le rate-limit public, inattaquable en ligne.
  - Comparaison en TEMPS CONSTANT (``hmac.compare_digest``) — pas d'oracle de
    timing sur la validité du code.

« Révocation » d'un code = rotation du ``pepper`` (nucléaire : invalide TOUS les
codes d'un coup) ; documentée comme telle. Un besoin de révocation par produit
imposerait une colonne d'override par-dessus, sans casser ce mécanisme.
"""

from __future__ import annotations

import hashlib
import hmac

# --- Alphabet base32 sans ambiguïté (constante figée + testée) --------------
# 32 signes = 24 lettres (A-Z MOINS ``I`` et ``O``) + 8 chiffres (2-9, donc
# MOINS ``0`` et ``1``). Aucun couple visuellement confondable (I/1, O/0) : un
# client lit le code sur l'étiquette et le retape sans hésitation. Exactement 32
# signes → chaque caractère encode 5 bits pleins (base32 propre). NE PAS
# réordonner ni compléter sans mettre à jour le test : tout changement modifie
# les codes déjà imprimés.
VERIFICATION_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

# Longueur du code affiché/saisi.
VERIFICATION_CODE_LENGTH = 6

_ALPHABET_SIZE = len(VERIFICATION_CODE_ALPHABET)  # 32 (invariant, vérifié en test)


def normalize_verification_serial(serial: object) -> str:
    """Normalise une série pour la dérivation : trim + majuscules.

    Identique à ``app.core.security.normalize_serial`` (strip + upper), réécrit
    ici pour garder ce module PUR (stdlib seule, aucune dépendance à la couche
    ``core``). L'app publique normalise la saisie AVANT de résoudre la série au
    miroir : le code doit être dérivé de la MÊME valeur normalisée, sinon le
    code affiché (intranet) et le code attendu (public) divergeraient.
    """

    return str(serial or "").strip().upper()


def normalize_verification_code(code: object) -> str:
    """Normalise un code SAISI avant comparaison : casse + espaces ignorés.

    Un client recopie le code depuis l'étiquette : on tolère les minuscules et
    tout espace (interne ou de bord) sans jamais changer la valeur comparée.
    Les caractères hors alphabet ne sont pas « corrigés » (un ``0`` tapé pour un
    ``O`` reste un ``0`` invalide) — le code imprimé ne contient de toute façon
    aucun caractère ambigu.
    """

    return "".join(str(code or "").split()).upper()


def _base32_custom(data: bytes, length: int) -> str:
    """Encode les ``length`` premiers groupes de 5 bits de ``data`` en base32.

    Big-endian, alphabet ``VERIFICATION_CODE_ALPHABET``. Déterministe : mêmes
    octets → même chaîne. ``length`` caractères consomment ``length*5`` bits en
    tête du digest (le reste est ignoré) ; un HMAC-SHA-256 (256 bits) couvre
    très largement les 30 bits d'un code de 6 caractères.
    """

    accumulator = 0
    bits = 0
    out: list[str] = []
    for byte in data:
        accumulator = (accumulator << 8) | byte
        bits += 8
        while bits >= 5 and len(out) < length:
            bits -= 5
            index = (accumulator >> bits) & 0x1F
            out.append(VERIFICATION_CODE_ALPHABET[index])
        if len(out) >= length:
            break
    return "".join(out)


def is_pepper_configured(pepper: object) -> bool:
    """Le pepper est-il exploitable ? (non vide après trim).

    Sans pepper, aucun code ne peut être dérivé : la fonctionnalité est alors
    considérée désactivée (formulaire public absent, fiche interne sans code).
    """

    return bool(str(pepper or "").strip())


def derive_verification_code(serial: object, pepper: object) -> str:
    """Retourne le code de vérification (6 signes) d'une série, ou ``""``.

    ``""`` si le pepper n'est pas configuré (jamais un code vide/factice sur une
    fiche). La série est normalisée (trim + majuscules) avant dérivation, de
    façon idempotente : passer une série déjà normalisée donne le même résultat.
    """

    if not is_pepper_configured(pepper):
        return ""
    normalized = normalize_verification_serial(serial)
    digest = hmac.new(
        str(pepper).encode("utf-8"),
        normalized.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    return _base32_custom(digest, VERIFICATION_CODE_LENGTH)


def verify_verification_code(serial: object, submitted_code: object, pepper: object) -> bool:
    """Le code saisi correspond-il à la série ? (comparaison en temps constant).

    ``False`` si le pepper est absent, si le code saisi est vide, ou s'il ne
    correspond pas. La comparaison passe TOUJOURS par ``hmac.compare_digest``
    (aucun court-circuit sur la longueur ou le 1ᵉʳ caractère) : le temps de
    réponse ne dépend pas d'où le code diverge.
    """

    expected = derive_verification_code(serial, pepper)
    if not expected:
        return False
    candidate = normalize_verification_code(submitted_code)
    if not candidate:
        return False
    return hmac.compare_digest(expected, candidate)
