"""Middleware ASGI de plafond de corps HTTP (durcissement C2).

Rôle du fichier : rejeter proprement (413) toute requête dont le corps dépasse
un plafond configurable, AVANT que l'application ne charge le corps en mémoire.
Couche : infrastructure (middleware transport).

Deux niveaux de contrôle, complémentaires :
1. **En-tête ``Content-Length``** : si présent et déjà au-dessus du plafond, on
   rejette immédiatement sans lire un seul octet du corps (défense rapide).
2. **Comptage du flux réel** : un client peut mentir sur ``Content-Length`` ou
   envoyer un corps *chunked* sans le déclarer. On enveloppe donc ``receive``
   pour additionner les octets réellement transmis et couper dès dépassement.

⚠️ Piège Starlette : NE PAS consommer le corps ici (pas de ``request.body()``).
On se contente d'envelopper ``receive`` — le corps reste disponible pour la
route. Le dépassement en cours de flux lève une exception interne
(``_BodyTooLarge``) captée avant que la réponse n'ait commencé ; comme toutes
les routes lisent le corps AVANT de produire leur réponse, la 413 peut être
émise proprement.

Effets de bord : aucun (ne touche ni base ni fichier) — pur transport.
"""

from __future__ import annotations

import json

from starlette.types import ASGIApp, Message, Receive, Scope, Send


class _BodyTooLarge(Exception):
    """Signale en interne que le corps a dépassé le plafond pendant sa lecture."""


def _content_length(scope: Scope) -> int | None:
    """Valeur entière de l'en-tête ``Content-Length`` (ou ``None`` si absent/illisible)."""
    for name, value in scope.get("headers", []):
        if name == b"content-length":
            try:
                return int(value)
            except (ValueError, TypeError):
                return None
    return None


def _wants_json(scope: Scope) -> bool:
    """Vrai si la 413 doit être rendue en JSON (routes API) plutôt qu'en texte.

    Heuristique simple : chemin sous ``/api`` OU en-tête ``Accept`` mentionnant
    ``application/json``. L'app mobile consomme du JSON, l'app web du HTML.
    """
    if scope.get("path", "").startswith("/api"):
        return True
    for name, value in scope.get("headers", []):
        if name == b"accept" and b"application/json" in value:
            return True
    return False


class BodyLimitMiddleware:
    """Plafonne la taille du corps des requêtes HTTP (413 au-delà).

    ``max_bytes`` : plafond en octets. Les requêtes sans corps (GET, HEAD…) ne
    sont pas affectées (aucun octet compté).

    ``path_overrides`` (mission SAV lot S8) : plafonds PLUS ÉLEVÉS pour des
    chemins nommément désignés, appliqués par préfixe exact ou sous-chemin
    (``/client/sav`` couvre ``/client/sav`` et ``/client/sav/…``). Sert le seul
    endroit de l'application PUBLIQUE qui accepte un upload — le dépôt d'une
    demande SAV avec photos — sans relever le plafond global, qui doit rester
    bas pour tout le reste de la surface publique. La correspondance la plus
    LONGUE gagne (jamais d'ordre de déclaration implicite).

    ``log_events`` (durcissement C7 point 10) : journalise chaque 413 dans le
    mini-Sentry existant (``record_system_event``, table ``error_logs``,
    catégorie ``security``) avec méthode + route — regroupé par catégorie
    (empreinte du mini-Sentry), donc AUCUN spam même sous martèlement (une
    seule ligne, compteur d'occurrences incrémenté). ``False`` par défaut :
    l'app PUBLIQUE (``app.public_main``) ne doit JAMAIS écrire dans la base
    principale (isolation F3, décision C3) — seul ``app.main`` (intranet)
    active explicitement ce paramètre.
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        max_bytes: int,
        log_events: bool = False,
        path_overrides: dict[str, int] | None = None,
    ) -> None:
        self.app = app
        self.max_bytes = int(max_bytes)
        self.log_events = log_events
        self.path_overrides = {
            str(prefix): int(value) for prefix, value in (path_overrides or {}).items()
        }

    def limit_for(self, path: str) -> int:
        """Plafond applicable à ce chemin (correspondance la plus LONGUE)."""
        if not self.path_overrides:
            return self.max_bytes
        cleaned = str(path or "")
        best_prefix = ""
        for prefix in self.path_overrides:
            if cleaned == prefix or cleaned.startswith(prefix + "/"):
                if len(prefix) > len(best_prefix):
                    best_prefix = prefix
        return self.path_overrides[best_prefix] if best_prefix else self.max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        max_bytes = self.limit_for(str(scope.get("path", "") or ""))
        declared = _content_length(scope)
        if declared is not None and declared > max_bytes:
            await self._reject(scope, send)
            return

        seen = 0
        response_started = False

        async def counting_receive() -> Message:
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > max_bytes:
                    raise _BodyTooLarge()
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, counting_receive, tracking_send)
        except _BodyTooLarge:
            # Si la réponse a déjà commencé (route ayant répondu avant de finir de
            # lire le corps — cas non observé dans cette application), on ne peut
            # plus émettre une 413 propre : on laisse remonter.
            if response_started:
                raise
            await self._reject(scope, send)

    @staticmethod
    def _log_413(scope: Scope) -> None:
        """Journalise le dépassement (best-effort, ne lève jamais)."""
        from app.core.logging import record_system_event

        method = str(scope.get("method", "") or "")[:10]
        path = str(scope.get("path", "") or "")[:255]
        record_system_event(
            "security",
            f"Corps de requête trop volumineux ({method} {path}).",
            metadata={"route": path, "method": method},
        )

    async def _reject(self, scope: Scope, send: Send) -> None:
        """Émet une réponse 413 propre (JSON pour l'API, texte pour le web)."""
        if self.log_events:
            self._log_413(scope)
        if _wants_json(scope):
            body = json.dumps(
                {"ok": False, "error": "Requête trop volumineuse."}
            ).encode("utf-8")
            content_type = b"application/json; charset=utf-8"
        else:
            body = (
                "Requête trop volumineuse : le fichier ou le corps dépasse la "
                "limite autorisée.".encode("utf-8")
            )
            content_type = b"text/plain; charset=utf-8"
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", content_type),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
