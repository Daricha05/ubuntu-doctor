// Types miroirs des schémas Pydantic du moteur (shared/api-contracts/openapi.json fait foi).

export type Severity = "critical" | "high" | "medium" | "low" | "info";
export type Confidence = "confirmed" | "high" | "medium" | "low" | "not_testable";
export type FindingStatus = "open" | "acknowledged" | "resolved" | "ignored";
export type Profile = "quick" | "standard" | "deep";
export type SessionStatus = "queued" | "running" | "completed" | "failed" | "cancelled";
export type CollectStatus = "ok" | "unavailable" | "permission_denied" | "timeout" | "error";
export type ModuleName =
  | "hardware" | "cpu" | "memory" | "storage" | "gpu" | "thermal" | "power"
  | "system" | "logs" | "network" | "security" | "performance";

export interface Measurement {
  collector_id: string;
  component: string;
  metric: string;
  value: unknown;
  unit: string | null;
  source: string;
  collected_at: string;
  status: CollectStatus;
  quality: string | null;
}

export interface Evidence {
  id: string | null;
  metric: string;
  observed_value: unknown;
  unit: string | null;
  source: string;
  collected_at: string;
  note: string | null;
}

export interface Recommendation {
  id: string | null;
  priority: number;
  action_type: string;
  title: string;
  description: string | null;
  requires_user_approval: boolean;
  repair_action_id: string | null;
  repair_params: Record<string, string>;
}

export interface Finding {
  id: string;
  uid: string | null;
  rule_id: string;
  rule_version: string;
  module: string;
  component: string | null;
  title: string;
  description: string | null;
  severity: Severity;
  confidence: Confidence;
  status: FindingStatus;
  evidence: Evidence[];
  probable_causes: string[];
  recommendations: Recommendation[];
  limitations: string[];
  requires_physical_test: boolean;
  correlated_with: string[];
}

export interface ModuleResult {
  module: string;
  status: "ok" | "partial" | "unavailable" | "failed" | "skipped";
  duration_ms: number;
  coverage: number;
  errors: string[];
}

export interface DomainScore {
  domain: string;
  weight: number;
  score: number | null;
  evaluated: boolean;
  partial: boolean;
  penalty: number;
}

export interface HealthScore {
  value: number | null;
  formula_version: string;
  coverage: number;
  domains: DomainScore[];
  not_evaluated: string[];
  disclaimer: string;
}

export interface DiagnosticSummary {
  id: string;
  system_id: string;
  profile: Profile;
  status: SessionStatus;
  progress: number;
  started_at: string | null;
  completed_at: string | null;
  ruleset_version: string;
  engine_version: string;
  modules: ModuleResult[];
  score: HealthScore | null;
  counts: Partial<Record<Severity, number>>;
  error: string | null;
}

export interface SystemSummary {
  os?: string | null;
  kernel?: string | null;
  arch?: string | null;
  cpu?: string | null;
  cpu_threads?: number | null;
  memory_bytes?: number | null;
  vendor?: string | null;
  model?: string | null;
  disks?: { name: string; model: string | null; kind: string; size_bytes: number }[];
  gpus?: { card: string; vendor: string | null; driver: string | null }[];
  firmware?: Record<string, string | null>;
}

export interface DiagnosticDetail extends DiagnosticSummary {
  findings: Finding[];
  system: SystemSummary;
}

export interface DiagnosticRequest {
  modules?: ModuleName[] | null;
  include_ai?: boolean;
  test_level?: Profile;
  log_window_hours?: number | null;
  network_targets?: string[] | null;
}

export interface ProgressEvent {
  event:
    | "diagnostic_started" | "module_started" | "finding_detected" | "module_completed"
    | "ai_analysis_started" | "diagnostic_completed" | "diagnostic_failed";
  diagnostic_id: string;
  progress: number;
  module?: string | null;
  finding_id?: string | null;
  message?: string | null;
}

export interface CollectorView {
  status: string;
  coverage: number;
  errors: string[];
  measurements: Measurement[];
  data: Record<string, any>;
}
export type SystemView = Record<string, CollectorView>;

export type Audience = "particulier" | "technicien";
export type AIProviderKind = "disabled" | "local" | "cloud";

export interface AIExplanation {
  finding_id: string;
  explanation: string;
  facts: string[];
  possible_causes: string[];
  complementary_tests: string[];
  evidence_refs: string[];
}
export interface AIResult {
  summary: string;
  explanations: AIExplanation[];
  cross_findings: string[];
  missing_data: string[];
  cited_findings: string[];
}
export interface AIAnalysisResponse {
  id: string;
  provider: AIProviderKind;
  model: string | null;
  prompt_version: string;
  result: AIResult | null;
  status: "ok" | "disabled" | "invalid_output" | "provider_error" | "consent_required";
  error: string | null;
}
export interface AIPayloadPreview {
  provider: AIProviderKind;
  model: string | null;
  destination: string | null;
  payload: Record<string, unknown>;
}

export interface RepairActionInfo {
  id: string;
  title: string;
  category: string;
  description: string;
  reversible: boolean;
  requires_privileges: boolean;
}
export interface RepairPreview {
  preview_id: string;
  action_id: string;
  title: string;
  category: string;
  description: string;
  impacts: string[];
  reversible: boolean;
  requires_privileges: boolean;
  command_display: string;
  params: Record<string, string>;
  estimated: Record<string, string>;
  expires_in_s: number;
}
export interface RepairResult {
  repair_action_id: string;
  status: "succeeded" | "failed" | "dry_run" | "rejected";
  exit_status: number | null;
  output_redacted: string;
  post_check: Record<string, unknown> | null;
}

export interface AISettings {
  provider: AIProviderKind;
  local_url: string;
  local_model: string;
  cloud_base_url: string;
  cloud_model: string;
  cloud_api_key_set: boolean;
  cloud_consent: boolean;
  timeout_s: number;
}
export interface AppSettings {
  language: "fr" | "en";
  theme: "system" | "light" | "dark";
  audience: Audience;
  ai: AISettings;
  privacy: { redact_logs: boolean; store_raw_outputs: boolean };
  retention: { metrics_days: number; sessions_days: number };
  diagnostics: {
    default_profile: Profile;
    log_window_hours: number;
    network_targets: string[];
    disk_free_warn_pct: number;
  };
}

export interface CompareResult {
  before: string;
  after: string;
  score_before: number | null;
  score_after: number | null;
  resolved: { id: string; title: string; severity: Severity }[];
  new: { id: string; title: string; severity: Severity }[];
  persisting: string[];
  changed: { id: string; before: { severity: Severity; confidence: Confidence }; after: { severity: Severity; confidence: Confidence } }[];
}

export interface Capabilities {
  tools: { command: string; package: string; purpose: string; available: boolean }[];
  missing_packages: string[];
  helper_installed: boolean;
}

export interface LiveSensor { chip: string; domain: string; label: string; value: number; high: number | null; critical: number | null }
export interface LiveSnapshot {
  ts: number;
  cpu: { total_pct: number | null; per_core_pct: number[]; iowait_pct: number; freq_mhz: number | null; freq_max_mhz: number | null; load: number[]; load_ratio: number; threads: number };
  memory: { total_bytes: number; available_bytes: number; used_pct: number; cached_bytes: number; swap_total_bytes: number; swap_used_pct: number };
  disk: { read_bytes: number | null; write_bytes: number | null; root_used_pct: number | null };
  network: { rx_bytes: number; tx_bytes: number };
  thermal: { sensors: LiveSensor[]; cpu_max: number | null; fans: { chip: string; label: string; rpm: number }[] };
  battery: { percent: number; plugged: boolean | null; secs_left: number | null } | null;
  uptime_s: number;
  process_count: number;
  top_processes: { pid: number; name: string; cpu_pct: number; rss_bytes: number }[];
}
