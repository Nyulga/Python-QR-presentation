"""Middlewares de durcissement intranet.

L'acces peut etre limite aux reseaux prives et les en-tetes securite sont
ajoutes a toutes les reponses.
"""

from ipaddress import ip_address, ip_network
from typing import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response

from app.core.config import Settings
from app.core.logging import record_security_event


class PrivateNetworkMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, settings: Settings) -> None:  # type: ignore[no-untyped-def]
        super().__init__(app)
        self.networks = []
        invalid_networks = []
        for item in settings.allowed_networks:
            try:
                self.networks.append(ip_network(item, strict=False))
            except ValueError:
                invalid_networks.append(item)
        if invalid_networks:
            raise RuntimeError(
                "APSYS_ALLOWED_NETWORKS contient une valeur invalide: "
                + ", ".join(invalid_networks)
            )

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        client_host = request.client.host if request.client else ""

        try:
            client_ip = ip_address(client_host)
        except ValueError:
            record_security_event(
                "private_network_denied",
                request=request,
                message=f"Adresse IP client illisible : '{client_host}'.",
            )
            return PlainTextResponse(
                "Client non autorise: adresse IP illisible. "
                "Verifie la configuration du reverse proxy ou de Container Manager.",
                status_code=403,
            )

        if not any(client_ip in network for network in self.networks):
            record_security_event(
                "private_network_denied",
                request=request,
                message=f"IP hors reseau autorise : {client_ip}.",
            )
            return PlainTextResponse(
                "Acces reserve a l'intranet. "
                f"IP vue par l'application: {client_ip}. "
                "Sur Synology/Docker, verifie APSYS_ALLOWED_NETWORKS "
                "(exemple: 127.0.0.1/32,::1/128,192.168.1.0/24,172.16.0.0/12).",
                status_code=403,
            )

        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    def __init__(
        self, app, settings: Settings, surface: str = "intranet"
    ) -> None:  # type: ignore[no-untyped-def]
        """``surface`` (durcissement P1-1) : ``"intranet"`` (défaut, app.main) ou
        ``"public"`` (app.public_main) — détermine QUELLE URL de base sert au
        contrôle HSTS (``app_is_https``/``public_is_https``), jamais le
        ``is_https`` global ambigu."""
        super().__init__(app)
        self.settings = settings
        self.surface = surface

    @property
    def _is_https(self) -> bool:
        return self.settings.public_is_https if self.surface == "public" else self.settings.app_is_https

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "geolocation=(), microphone=(), camera=(self), usb=(), payment=()",
        )
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "font-src 'self'; "
            "img-src 'self' data: blob:; "
            "media-src 'self' blob:; "
            "connect-src 'self'; "
            "manifest-src 'self'; "
            "base-uri 'self'; "
            "frame-ancestors 'none'",
        )
        if self.settings.enable_hsts and self.settings.is_production and self._is_https:
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        return response
