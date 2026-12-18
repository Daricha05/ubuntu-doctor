from __future__ import annotations

from enum import Enum

from pydantic import Field

from .common import StrictModel


class RepairCategory(str, Enum):
    cleanup = "cleanup"
    config = "config"
    service = "service"
    package = "package"


class RepairPreviewRequest(StrictModel):
    action_id: str = Field(pattern=r"^[a-z0-9_.]{3,64}$")
    params: dict[str, str] = Field(default_factory=dict)
    finding_uid: str | None = None


class RepairPreview(StrictModel):
    preview_id: str
    action_id: str
    title: str
    category: RepairCategory
    description: str
    impacts: list[str]
    reversible: bool
    requires_privileges: bool
    command_display: str
    params: dict[str, str]
    estimated: dict[str, str] = Field(default_factory=dict)
    expires_in_s: int


class RepairExecuteRequest(StrictModel):
    preview_id: str
    approved: bool
    dry_run: bool = False


class RepairResult(StrictModel):
    repair_action_id: str
    status: str            # succeeded | failed | dry_run | rejected
    exit_status: int | None = None
    output_redacted: str = ""
    post_check: dict | None = None
