"""Protection de l'API locale (CDC §9.3, §12.4).

- jeton de session aléatoire (en-tête ``Authorization: Bearer`` ou
  paramètre ``token`` pour la WebSocket uniquement) ;
- contrôle des en-têtes Host et Origin (anti DNS-rebinding / CSRF) ;
- limite de taille des requêtes.
"""
from __future__ import annotations

import hmac
from urllib.parse import parse_qs

from starlette.types import ASGIApp, Receive, Scope, Send

from .config import Settings

_PUBLIC_PATHS = {"/api/v1/health"}


def _host_ok(host_header: str | None, settings: Settings) -> bool:
    if not host_header:
        return False
    host = host_header.strip().lower()
    if host.startswith("["):  # IPv6 [::1]:port
        host = host[1: host.find("]")]
    else:
        host = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
    return host in {"127.0.0.1", "localhost", "::1"} or (settings.dev_mode and host == "testserver")


def token_matches(provided: str | None, settings: Settings) -> bool:
    if not provided:
        return False
    return hmac.compare_digest(provided.encode(), settings.session_token.encode())


class LocalSecurityMiddleware:
    """Middleware ASGI pur (fonctionne aussi pour les WebSockets)."""

    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.settings = settings

    async def _reject(self, scope: Scope, receive: Receive, send: Send, code: int, msg: str) -> None:
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 4401 if code == 401 else 4403})
            return
        body = ('{"detail":"%s"}' % msg).encode()
        await send({"type": "http.response.start", "status": code,
                    "headers": [(b"content-type", b"application/json"),
                                (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}

        if not _host_ok(headers.get("host"), self.settings):
            await self._reject(scope, receive, send, 403, "host refusé")
            return

        origin = headers.get("origin")
        if origin and origin not in self.settings.allowed_origins:
            await self._reject(scope, receive, send, 403, "origine refusée")
            return

        # Pré-requêtes CORS : laissées au middleware CORS (pas de données servies).
        if scope["type"] == "http" and scope.get("method") == "OPTIONS":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if path not in _PUBLIC_PATHS:
            token = None
            auth = headers.get("authorization", "")
            if auth.lower().startswith("bearer "):
                token = auth[7:].strip()
            elif scope["type"] == "websocket":
                qs = parse_qs(scope.get("query_string", b"").decode())
                token = (qs.get("token") or [None])[0]
            if not token_matches(token, self.settings):
                await self._reject(scope, receive, send, 401, "jeton invalide")
                return

        if scope["type"] == "http":
            length = headers.get("content-length")
            if length and length.isdigit() and int(length) > self.settings.max_request_bytes:
                await self._reject(scope, receive, send, 413, "requete trop volumineuse")
                return

        await self.app(scope, receive, send)
