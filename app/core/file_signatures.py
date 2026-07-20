"""Détection du vrai type d'un fichier d'après ses *magic bytes* (durcissement C2).

Rôle du fichier : utilitaire pur (aucune dépendance framework/BD ni sur les
autres couches — placé dans ``app.core`` pour être importable partout sans
cycle) qui inspecte les premiers octets d'un contenu binaire pour en déduire le
type réel. Le ``Content-Type`` HTTP et l'extension du fichier sont déclarés par
le client et donc falsifiables ; seule la signature réelle fait foi avant de
stocker ou de servir un fichier.

Couvre les images acceptées pour les photos d'emballage des bons de livraison
(JPEG / PNG / WEBP / GIF / HEIC) — cf. ``DeliveryNoteRepository`` — et se
distingue de ``app.domain.public_assets.sniff_asset_content_type`` (assets
publics du miroir : images sans HEIC, PDF, vidéos) volontairement laissé
inchangé pour ne pas modifier le périmètre public.
"""

from __future__ import annotations

# Marques ISO-BMFF (boîte ``ftyp``) identifiant les fichiers HEIC/HEIF. La marque
# se lit aux octets 8-12 quand les octets 4-8 valent ``ftyp``.
_HEIC_BRANDS = frozenset(
    {b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx", b"heif", b"mif1", b"msf1"}
)


def sniff_image_type(content: bytes) -> str | None:
    """Renvoie le type MIME image réel d'après les *magic bytes*, ou ``None``.

    Reconnaît JPEG, PNG, GIF, WEBP et HEIC/HEIF. ``None`` si la signature est
    inconnue (contenu vide, fichier non-image, ou image d'un format non géré).
    """
    if not content:
        return None
    header = bytes(content[:16])
    if header.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if header.startswith(b"GIF87a") or header.startswith(b"GIF89a"):
        return "image/gif"
    # WebP : conteneur RIFF avec la marque "WEBP" aux octets 8-12.
    if header.startswith(b"RIFF") and header[8:12] == b"WEBP":
        return "image/webp"
    # HEIC/HEIF : boîte ISO-BMFF ``ftyp`` (octets 4-8) + marque connue (octets 8-12).
    if header[4:8] == b"ftyp" and header[8:12] in _HEIC_BRANDS:
        return "image/heic"
    return None
