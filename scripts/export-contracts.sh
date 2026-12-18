#!/usr/bin/env bash
# Régénère shared/api-contracts à partir des schémas Pydantic.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/backend"
python3 - <<'PY'
import json, pathlib
from app.core.config import Settings
from app.main import create_app
from app.schemas.ai import AIResult
from app.schemas.common import Measurement
from app.schemas.diagnostics import DiagnosticDetail
from app.schemas.findings import Finding
out = pathlib.Path("../shared/api-contracts")
out.mkdir(exist_ok=True)
(out / "openapi.json").write_text(json.dumps(create_app(Settings(dev_mode=True, session_token="x")).openapi(), indent=2, ensure_ascii=False))
for name, model in [("finding", Finding), ("measurement", Measurement), ("ai-result", AIResult), ("diagnostic-detail", DiagnosticDetail)]:
    (out / f"{name}.schema.json").write_text(json.dumps(model.model_json_schema(), indent=2, ensure_ascii=False))
print("contrats exportés")
PY
