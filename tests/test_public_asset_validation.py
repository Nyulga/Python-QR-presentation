"""Tests purs (sans base) de la validation des assets publics — audit A01.

Vérifient que la détection par *magic bytes* (`sniff_asset_content_type`) et le
durcissement de `_validate_public_asset_file` rejettent un fichier dont le contenu
réel ne correspond pas au Content-Type déclaré (p.ex. HTML déguisé en image).
"""

from types import SimpleNamespace

from app.domain.mirror_sync import MirrorSyncService, sniff_asset_content_type

# Échantillons minimaux : en-tête (magic bytes) + remplissage neutre.
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
GIF = b"GIF89a" + b"\x00" * 32
WEBP = b"RIFF\x00\x00\x00\x00WEBP" + b"\x00" * 32
PDF = b"%PDF-1.7\n" + b"\x00" * 32
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 16
WEBM = b"\x1aE\xdf\xa3" + b"\x00" * 32
HTML = b"<html><body>x</body></html>"


def test_sniff_detects_known_types():
    assert sniff_asset_content_type(PNG) == "image/png"
    assert sniff_asset_content_type(JPEG) == "image/jpeg"
    assert sniff_asset_content_type(GIF) == "image/gif"
    assert sniff_asset_content_type(WEBP) == "image/webp"
    assert sniff_asset_content_type(PDF) == "application/pdf"
    assert sniff_asset_content_type(MP4) == "video/mp4"
    assert sniff_asset_content_type(WEBM) == "video/webm"


def test_sniff_rejects_unknown_and_empty():
    assert sniff_asset_content_type(HTML) is None
    assert sniff_asset_content_type(b"") is None


def _validate(key: str, content: bytes, content_type: str):
    """Appelle la méthode de validation sans instancier le service complet.

    La méthode n'utilise que `self.PUBLIC_ASSETS` : un stub léger suffit, ce qui
    garde le test pur (aucune connexion base).
    """
    stub = SimpleNamespace(PUBLIC_ASSETS=MirrorSyncService.PUBLIC_ASSETS)
    return MirrorSyncService._validate_public_asset_file(
        stub, key, {"content": content, "content_type": content_type}
    )


def test_validate_accepts_genuine_png():
    ok, _ = _validate("photo", PNG, "image/png")
    assert ok is True


def test_validate_rejects_html_disguised_as_jpeg():
    ok, msg = _validate("photo", HTML, "image/jpeg")
    assert ok is False
    assert "signature" in msg.lower()


def test_validate_rejects_type_mismatch():
    # Vrai PNG mais déclaré comme JPEG -> incohérence détectée.
    ok, _ = _validate("photo", PNG, "image/jpeg")
    assert ok is False


def test_validate_rejects_disallowed_type():
    # PDF n'est pas autorisé pour l'asset "photo" (images seulement).
    ok, _ = _validate("photo", PDF, "application/pdf")
    assert ok is False


def test_validate_rejects_oversize():
    big = JPEG + b"\x00" * (5 * 1024 * 1024 + 1)
    ok, msg = _validate("photo", big, "image/jpeg")
    assert ok is False
    assert "volumineux" in msg.lower()
