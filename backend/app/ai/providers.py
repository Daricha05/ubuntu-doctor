"""Fournisseurs IA : local (Ollama), cloud (API compatible OpenAI), désactivé.

Aucun fournisseur ne reçoit d'outil : le modèle ne peut que produire du texte.
"""
from __future__ import annotations

from typing import Protocol

import httpx

from ..schemas.ai import AIProviderKind
from ..schemas.settings import AISettings


class ProviderError(RuntimeError):
    pass


class Provider(Protocol):
    kind: AIProviderKind
    model: str | None
    destination: str | None

    def complete(self, messages: list[dict], schema: dict) -> str: ...


class OllamaProvider:
    kind = AIProviderKind.local

    def __init__(self, base_url: str, model: str, timeout: float, transport: httpx.BaseTransport | None = None):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.destination = self.base_url
        self.timeout = timeout
        self.transport = transport

    def complete(self, messages: list[dict], schema: dict) -> str:
        body = {"model": self.model, "messages": messages, "stream": False, "format": schema,
                "options": {"temperature": 0.1}}
        try:
            with httpx.Client(timeout=self.timeout, transport=self.transport) as c:
                r = c.post(f"{self.base_url}/api/chat", json=body)
                r.raise_for_status()
                return r.json()["message"]["content"]
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise ProviderError(f"Ollama : {exc}") from exc


class OpenAICompatibleProvider:
    kind = AIProviderKind.cloud

    def __init__(self, base_url: str, model: str, api_key: str, timeout: float,
                 transport: httpx.BaseTransport | None = None):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.destination = self.base_url
        self._key = api_key
        self.timeout = timeout
        self.transport = transport

    def complete(self, messages: list[dict], schema: dict) -> str:
        body = {"model": self.model, "messages": messages, "temperature": 0.1,
                "response_format": {"type": "json_object"}}
        try:
            with httpx.Client(timeout=self.timeout, transport=self.transport) as c:
                r = c.post(f"{self.base_url}/chat/completions", json=body,
                           headers={"Authorization": f"Bearer {self._key}"})
                r.raise_for_status()
                return r.json()["choices"][0]["message"]["content"]
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            # ne jamais inclure la clé dans le message
            raise ProviderError(f"API cloud : {type(exc).__name__}") from exc


def make_provider(cfg: AISettings, api_key: str | None, transport: httpx.BaseTransport | None = None) -> Provider | None:
    if cfg.provider == AIProviderKind.local:
        return OllamaProvider(cfg.local_url, cfg.local_model, cfg.timeout_s, transport)
    if cfg.provider == AIProviderKind.cloud:
        if not api_key:
            raise ProviderError("clé API cloud non configurée")
        return OpenAICompatibleProvider(cfg.cloud_base_url, cfg.cloud_model, api_key, cfg.timeout_s, transport)
    return None
