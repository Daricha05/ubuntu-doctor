// Client de l'API locale. Le jeton de session est fourni par le processus Tauri
// (commande `backend_config`) et n'est jamais persisté côté interface.
import type {
  AIAnalysisResponse, AIPayloadPreview, AppSettings, Audience, Capabilities, CompareResult,
  DiagnosticDetail, DiagnosticRequest, DiagnosticSummary, Finding, FindingStatus, Measurement,
  LiveSnapshot, ProgressEvent, RepairActionInfo, RepairPreview, RepairResult, SystemView,
} from "../types/api";

export interface BackendConfig {
  baseUrl: string; // http://127.0.0.1:PORT
  token: string;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

let configPromise: Promise<BackendConfig> | null = null;

function isTauri(): boolean {
  return typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
}

async function loadConfig(): Promise<BackendConfig> {
  if (isTauri()) {
    const { invoke } = await import("@tauri-apps/api/core");
    // Le moteur peut mettre quelques secondes à démarrer : on réessaie.
    for (let i = 0; i < 50; i++) {
      try {
        const cfg = await invoke<{ base_url: string; token: string }>("backend_config");
        return { baseUrl: cfg.base_url, token: cfg.token };
      } catch {
        await new Promise((r) => setTimeout(r, 200));
      }
    }
    throw new ApiError(0, "Le moteur local n'a pas démarré.");
  }
  const port = import.meta.env.VITE_UDA_PORT ?? "8765";
  return { baseUrl: `http://127.0.0.1:${port}`, token: import.meta.env.VITE_UDA_TOKEN ?? "" };
}

export function getConfig(): Promise<BackendConfig> {
  configPromise ??= loadConfig();
  return configPromise;
}

/** Tests uniquement. */
export function setConfigForTests(cfg: BackendConfig | null): void {
  configPromise = cfg ? Promise.resolve(cfg) : null;
}

const PREFIX = "/api/v1";

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const cfg = await getConfig();
  const res = await fetch(`${cfg.baseUrl}${PREFIX}${path}`, {
    method,
    headers: {
      Authorization: `Bearer ${cfg.token}`,
      ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const j = await res.json();
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {
      /* corps non JSON */
    }
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}

async function download(path: string, filename: string): Promise<void> {
  const cfg = await getConfig();
  const res = await fetch(`${cfg.baseUrl}${PREFIX}${path}`, { headers: { Authorization: `Bearer ${cfg.token}` } });
  if (!res.ok) throw new ApiError(res.status, res.statusText);
  const blob = await res.blob();
  if (isTauri()) {
    // WebKitGTK ne gère pas les téléchargements de blobs : boîte de dialogue native + écriture fichier.
    const { save } = await import("@tauri-apps/plugin-dialog");
    const { writeFile } = await import("@tauri-apps/plugin-fs");
    const target = await save({ defaultPath: filename });
    if (target) await writeFile(target, new Uint8Array(await blob.arrayBuffer()));
    return;
  }
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export const api = {
  health: () => request<{ status: string; version: string }>("GET", "/health"),
  system: {
    overview: () => request<SystemView>("GET", "/system/overview"),
    hardware: () => request<SystemView>("GET", "/system/hardware"),
    processes: () => request<SystemView>("GET", "/system/processes"),
    sensors: () => request<SystemView>("GET", "/system/sensors"),
    storage: () => request<SystemView>("GET", "/system/storage"),
    network: () => request<SystemView>("GET", "/system/network"),
    capabilities: () => request<Capabilities>("GET", "/system/capabilities"),
    live: () => request<LiveSnapshot>("GET", "/system/live"),
  },
  diagnostics: {
    quick: (req: DiagnosticRequest = {}) =>
      request<{ diagnostic_id: string; status: string; progress: number }>("POST", "/diagnostics/quick", req),
    full: (req: DiagnosticRequest) =>
      request<{ diagnostic_id: string; status: string; progress: number }>("POST", "/diagnostics/full", req),
    get: (id: string) => request<DiagnosticDetail>("GET", `/diagnostics/${id}`),
    latest: () => request<DiagnosticSummary | null>("GET", "/diagnostics/latest"),
    findings: (id: string, f: Partial<Record<"severity" | "confidence" | "module" | "status", string>> = {}) => {
      const q = new URLSearchParams(Object.entries(f).filter(([, v]) => v) as [string, string][]).toString();
      return request<Finding[]>("GET", `/diagnostics/${id}/findings${q ? `?${q}` : ""}`);
    },
    setFindingStatus: (uid: string, status: FindingStatus) =>
      request<{ uid: string; status: FindingStatus }>("PATCH", `/diagnostics/findings/${uid}`, { status }),
    measurements: (id: string) => request<Measurement[]>("GET", `/diagnostics/${id}/measurements`),
    modulesData: (id: string) => request<Record<string, Record<string, any>>>("GET", `/diagnostics/${id}/modules-data`),
    cancel: (id: string) => request<{ cancelled: boolean }>("POST", `/diagnostics/${id}/cancel`),
    events: (id: string) =>
      request<{ status: string; progress: number; events: ProgressEvent[] }>("GET", `/diagnostics/${id}/events`),
    aiAnalysis: (id: string, audience: Audience, question?: string, consent_cloud = false) =>
      request<AIAnalysisResponse>("POST", `/diagnostics/${id}/ai-analysis`, { audience, question, consent_cloud }),
    aiPreview: (id: string, audience: Audience, question?: string) =>
      request<AIPayloadPreview>("POST", `/diagnostics/${id}/ai-preview`, { audience, question }),
    aiList: (id: string) => request<AIAnalysisResponse[]>("GET", `/diagnostics/${id}/ai-analyses`),
  },
  history: {
    list: (limit = 50) => request<DiagnosticSummary[]>("GET", `/history?limit=${limit}`),
    compare: (a: string, b: string) => request<CompareResult>("GET", `/history/compare?a=${a}&b=${b}`),
    metric: (metric: string, component?: string) =>
      request<{ component: string; value: number; unit: string | null; recorded_at: string }[]>(
        "GET", `/history/metrics?metric=${metric}${component ? `&component=${encodeURIComponent(component)}` : ""}`),
    remove: (id: string) => request<{ deleted: string }>("DELETE", `/history/${id}`),
    purge: () => request<{ purged: boolean }>("POST", "/history/purge", { confirm: true }),
  },
  reports: {
    json: (id: string) => request<Record<string, unknown>>("GET", `/reports/${id}`),
    downloadPdf: (id: string) => download(`/reports/${id}/pdf`, `ubuntu-doctor-${id}.pdf`),
    downloadJson: (id: string) => download(`/reports/${id}/json`, `ubuntu-doctor-${id}.json`),
  },
  repair: {
    actions: () => request<RepairActionInfo[]>("GET", "/repair/actions"),
    preview: (action_id: string, params: Record<string, string> = {}, finding_uid?: string) =>
      request<RepairPreview>("POST", "/repair/preview", { action_id, params, finding_uid }),
    execute: (preview_id: string, approved: boolean, dry_run = false) =>
      request<RepairResult>("POST", "/repair/execute", { preview_id, approved, dry_run }),
    history: () => request<Record<string, any>[]>("GET", "/repair/history"),
  },
  settings: {
    get: () => request<AppSettings>("GET", "/settings"),
    put: (s: Partial<AppSettings> & { cloud_api_key?: string }) => request<AppSettings>("PUT", "/settings", s),
  },
};

/** Abonnement WebSocket aux événements ; renvoie une fonction de fermeture. */
export async function subscribeProgress(
  id: string,
  onEvent: (e: ProgressEvent) => void,
  onClose: (clean: boolean) => void,
): Promise<() => void> {
  const cfg = await getConfig();
  const wsUrl = cfg.baseUrl.replace(/^http/, "ws") + `${PREFIX}/ws/diagnostics/${id}?token=${encodeURIComponent(cfg.token)}`;
  const ws = new WebSocket(wsUrl);
  let done = false;
  ws.onmessage = (m) => {
    const ev = JSON.parse(m.data) as ProgressEvent;
    if (ev.event === "diagnostic_completed" || ev.event === "diagnostic_failed") done = true;
    onEvent(ev);
  };
  ws.onclose = () => onClose(done);
  ws.onerror = () => ws.close();
  return () => ws.close();
}
