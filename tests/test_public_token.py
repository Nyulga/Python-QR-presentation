"""Tests unitaires du service de jeton opaque public (LOT 4 — anti-énumération).

Vérifie que le jeton est URL-safe, unique et non devinable, que la validation
rejette les entrées malformées, et que l'URL construite n'expose JAMAIS le
numéro de série (cœur de la protection contre l'énumération).
"""

from __future__ import annotations

import re

from app.domain.services.public_token import (
    DEFAULT_PUBLIC_TOKEN_TEMPLATE,
    build_public_token_url,
    generate_public_token,
    is_valid_public_token,
)


class TestGenerate:
    def test_token_is_url_safe_and_non_empty(self):
        token = generate_public_token()
        assert token
        assert re.fullmatch(r"[A-Za-z0-9_-]+", token)

    def test_tokens_are_unique(self):
        # Collision sur ~80 bits : statistiquement impossible sur 2000 tirages.
        tokens = {generate_public_token() for _ in range(2000)}
        assert len(tokens) == 2000

    def test_generated_token_passes_validation(self):
        assert is_valid_public_token(generate_public_token())


class TestValidate:
    def test_rejects_empty(self):
        assert not is_valid_public_token("")

    def test_rejects_bad_chars(self):
        assert not is_valid_public_token("abc!def$ghij")

    def test_rejects_too_short(self):
        assert not is_valid_public_token("abc")

    def test_rejects_path_traversal(self):
        assert not is_valid_public_token("../../etc/passwd")

    def test_accepts_typical_token(self):
        assert is_valid_public_token("Xk7Qm2Lp9Rt4")


class TestBuildUrl:
    def test_builds_token_path(self):
        url = build_public_token_url(
            "Xk7Qm2Lp9Rt4",
            "https://intra.example",
            DEFAULT_PUBLIC_TOKEN_TEMPLATE,
            mirror_base_url="https://sav.votre-domaine.fr",
        )
        assert url == "https://sav.votre-domaine.fr/p/Xk7Qm2Lp9Rt4"

    def test_serial_never_leaks_in_url(self):
        # Le numéro de série n'est pas un paramètre du builder : il ne peut pas
        # apparaître dans l'URL (différence fondamentale avec build_serial_url).
        url = build_public_token_url(
            "Xk7Qm2Lp9Rt4",
            "",
            DEFAULT_PUBLIC_TOKEN_TEMPLATE,
            mirror_base_url="https://sav.votre-domaine.fr",
        )
        assert "sn=" not in url
        assert "?" not in url

    def test_falls_back_on_bad_template(self):
        url = build_public_token_url(
            "Xk7Qm2Lp9Rt4",
            "",
            "{cle_inconnue}/x",
            mirror_base_url="https://sav.votre-domaine.fr",
        )
        assert url == "https://sav.votre-domaine.fr/p/Xk7Qm2Lp9Rt4"
