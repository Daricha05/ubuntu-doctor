-- Ubuntu Doctor AI — schéma initial (CDC §10)
CREATE TABLE IF NOT EXISTS systems (
    id              TEXT PRIMARY KEY,
    hostname_pseudo TEXT NOT NULL,
    distribution    TEXT,
    architecture    TEXT,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS hardware_components (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    system_id       TEXT NOT NULL REFERENCES systems(id) ON DELETE CASCADE,
    session_id      TEXT REFERENCES diagnostic_sessions(id) ON DELETE CASCADE,
    type            TEXT NOT NULL,
    vendor          TEXT,
    model           TEXT,
    properties_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS diagnostic_sessions (
    id              TEXT PRIMARY KEY,
    system_id       TEXT NOT NULL REFERENCES systems(id) ON DELETE CASCADE,
    profile         TEXT NOT NULL,
    status          TEXT NOT NULL,
    progress        INTEGER NOT NULL DEFAULT 0,
    request_json    TEXT NOT NULL DEFAULT '{}',
    started_at      TEXT,
    completed_at    TEXT,
    ruleset_version TEXT NOT NULL,
    engine_version  TEXT NOT NULL,
    score_json      TEXT,
    system_json     TEXT,
    rule_errors_json TEXT,
    error           TEXT
);
CREATE INDEX IF NOT EXISTS idx_sessions_system ON diagnostic_sessions(system_id, started_at);

CREATE TABLE IF NOT EXISTS diagnostic_modules (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  TEXT NOT NULL REFERENCES diagnostic_sessions(id) ON DELETE CASCADE,
    module      TEXT NOT NULL,
    status      TEXT NOT NULL,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    coverage    REAL NOT NULL DEFAULT 0,
    errors_json TEXT NOT NULL DEFAULT '[]',
    data_json   TEXT NOT NULL DEFAULT '{}'
);

-- Mesures brutes normalisées, stockées séparément des constats.
CREATE TABLE IF NOT EXISTS measurements (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id   TEXT NOT NULL REFERENCES diagnostic_sessions(id) ON DELETE CASCADE,
    collector_id TEXT NOT NULL,
    component    TEXT NOT NULL,
    metric       TEXT NOT NULL,
    value_json   TEXT,
    unit         TEXT,
    source       TEXT NOT NULL,
    status       TEXT NOT NULL,
    quality      TEXT,
    collected_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_measurements_session ON measurements(session_id);

CREATE TABLE IF NOT EXISTS findings (
    uid          TEXT PRIMARY KEY,
    session_id   TEXT NOT NULL REFERENCES diagnostic_sessions(id) ON DELETE CASCADE,
    finding_id   TEXT NOT NULL,
    rule_id      TEXT NOT NULL,
    rule_version TEXT NOT NULL,
    module       TEXT NOT NULL,
    severity     TEXT NOT NULL,
    confidence   TEXT NOT NULL,
    title        TEXT NOT NULL,
    status       TEXT NOT NULL,
    finding_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_findings_session ON findings(session_id);

CREATE TABLE IF NOT EXISTS evidence (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    finding_uid  TEXT NOT NULL REFERENCES findings(uid) ON DELETE CASCADE,
    metric       TEXT NOT NULL,
    value_json   TEXT,
    unit         TEXT,
    source       TEXT NOT NULL,
    collected_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS recommendations (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    finding_uid  TEXT NOT NULL REFERENCES findings(uid) ON DELETE CASCADE,
    priority     INTEGER NOT NULL,
    action_type  TEXT NOT NULL,
    description  TEXT
);

CREATE TABLE IF NOT EXISTS metrics_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    system_id   TEXT NOT NULL REFERENCES systems(id) ON DELETE CASCADE,
    session_id  TEXT REFERENCES diagnostic_sessions(id) ON DELETE CASCADE,
    metric      TEXT NOT NULL,
    component   TEXT NOT NULL,
    value       REAL NOT NULL,
    unit        TEXT,
    recorded_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_metrics_lookup ON metrics_history(system_id, metric, recorded_at);

CREATE TABLE IF NOT EXISTS repair_actions (
    id           TEXT PRIMARY KEY,
    system_id    TEXT NOT NULL REFERENCES systems(id) ON DELETE CASCADE,
    action_id    TEXT NOT NULL,
    params_json  TEXT NOT NULL DEFAULT '{}',
    preview_json TEXT NOT NULL,
    approval     TEXT,
    status       TEXT NOT NULL,
    finding_uid  TEXT,
    created_at   TEXT NOT NULL,
    expires_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS repair_logs (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    repair_action_id TEXT NOT NULL REFERENCES repair_actions(id) ON DELETE CASCADE,
    command          TEXT NOT NULL,
    output_redacted  TEXT,
    exit_status      INTEGER,
    post_check_json  TEXT,
    created_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_analyses (
    id             TEXT PRIMARY KEY,
    session_id     TEXT NOT NULL REFERENCES diagnostic_sessions(id) ON DELETE CASCADE,
    provider       TEXT NOT NULL,
    model          TEXT,
    prompt_version TEXT NOT NULL,
    status         TEXT NOT NULL,
    result_json    TEXT,
    error          TEXT,
    created_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_settings (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reports (
    id         TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES diagnostic_sessions(id) ON DELETE CASCADE,
    format     TEXT NOT NULL,
    path       TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS schema_migrations (
    version    TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL
);
