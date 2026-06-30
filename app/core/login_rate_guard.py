"""Garde composite pour les endpoints de connexion.

Combine deux limiteurs independants :
  - un limiteur global par IP (bloque le spray multi-comptes)
  - un limiteur par IP+identifiant (bloque la force brute sur un compte)

Chaque ``RateLimiter`` reste responsable d'une seule clé (SRP). Ce module
assemble la politique de connexion sans modifier ``RateLimiter`` (OCP).
"""

from __future__ import annotations

from app.core.rate_limit import RateLimiter


class LoginRateGuard:
    """Politique de connexion composite : globalIP + IP+user."""

    def __init__(
        self,
        *,
        ip_max: int,
        user_max: int,
        window_seconds: int,
    ) -> None:
        self._ip_limiter = RateLimiter(ip_max, window_seconds)
        self._user_limiter = RateLimiter(user_max, window_seconds)

    def allow(self, ip: str, username: str) -> bool:
        """Retourne True uniquement si les deux limites sont respectées.

        Les deux compteurs sont toujours consultés (sans court-circuit) afin
        que les événements soient enregistrés même quand l'autre limite bloque.
        """
        ip_ok = self._ip_limiter.allow(ip)
        user_ok = self._user_limiter.allow(f"{ip}:{username.lower()}")
        return ip_ok and user_ok
