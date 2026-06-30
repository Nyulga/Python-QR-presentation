"""Service des numeros de serie : lien QR et generation de plages."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

from app.core.security import normalize_serial
from app.domain.repositories import (
    AbstractProductRepository,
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

    def __init__(self, products: AbstractProductRepository) -> None:
        self.products = products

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
        width = max(1, preferred_width)
        start_static = normalize_serial(start_static)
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
