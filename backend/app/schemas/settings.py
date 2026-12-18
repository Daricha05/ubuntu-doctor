from __future__ import annotations

from enum import Enum

from pydantic import Field, field_validator

from .ai import AIProviderKind, Audience
from .common import StrictModel


class Theme(str, Enum):
    system = "system"
    light = "light"
    dark = "dark"


class Language(str, Enum):
    fr = "fr"
    en = "en"


class AISettings(StrictModel):
    provider: AIProviderKind = AIProviderKind.disabled
    local_url: str = "http://127.0.0.1:11434"
    local_model: str = "llama3.1:8b"
    cloud_base_url: str = "https://api.openai.com/v1"
    cloud_model: str = "gpt-4o-mini"
    # La clé n'est jamais renvoyée par l'API : seulement son existence.
    cloud_api_key_set: bool = False
    cloud_consent: bool = False
    timeout_s: int = Field(default=60, ge=5, le=600)

    @field_validator("local_url")
    @classmethod
    def _local_must_be_loopback(cls, v: str) -> str:
        if not v.startswith(("http://127.0.0.1", "http://localhost", "http://[::1]")):
            raise ValueError("le fournisseur local doit être sur loopback")
        return v

    @field_validator("cloud_base_url")
    @classmethod
    def _cloud_https(cls, v: str) -> str:
        if not v.startswith("https://"):
            raise ValueError("le fournisseur cloud doit utiliser HTTPS")
        return v


class PrivacySettings(StrictModel):
    redact_logs: bool = True
    store_raw_outputs: bool = False


class RetentionSettings(StrictModel):
    metrics_days: int = Field(default=90, ge=1, le=3650)
    sessions_days: int = Field(default=365, ge=1, le=3650)


class DiagnosticSettings(StrictModel):
    default_profile: str = Field(default="standard", pattern="^(quick|standard|deep)$")
    log_window_hours: int = Field(default=24, ge=1, le=720)
    network_targets: list[str] = Field(default_factory=lambda: ["1.1.1.1", "9.9.9.9"], max_length=5)
    disk_free_warn_pct: float = Field(default=10.0, ge=1, le=50)

    @field_validator("network_targets")
    @classmethod
    def _targets(cls, v: list[str]) -> list[str]:
        import re
        pat = re.compile(r"^[A-Za-z0-9.\-:]{1,253}$")
        for t in v:
            if not pat.match(t) or t.startswith("-"):
                raise ValueError(f"cible réseau invalide : {t!r}")
        return v


class AppSettings(StrictModel):
    language: Language = Language.fr
    theme: Theme = Theme.dark
    audience: Audience = Audience.particulier
    ai: AISettings = Field(default_factory=AISettings)
    privacy: PrivacySettings = Field(default_factory=PrivacySettings)
    retention: RetentionSettings = Field(default_factory=RetentionSettings)
    diagnostics: DiagnosticSettings = Field(default_factory=DiagnosticSettings)


class AppSettingsUpdate(StrictModel):
    """Mise à jour partielle ; la clé API cloud est un champ en écriture seule."""

    language: Language | None = None
    theme: Theme | None = None
    audience: Audience | None = None
    ai: AISettings | None = None
    privacy: PrivacySettings | None = None
    retention: RetentionSettings | None = None
    diagnostics: DiagnosticSettings | None = None
    cloud_api_key: str | None = Field(default=None, max_length=500)
