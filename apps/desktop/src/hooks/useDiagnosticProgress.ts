import { useEffect, useState } from "react";
import { api, subscribeProgress } from "../services/api";
import type { ProgressEvent } from "../types/api";

export interface ProgressState {
  events: ProgressEvent[];
  progress: number;
  status: "idle" | "running" | "completed" | "failed";
  currentModule: string | null;
  transport: "websocket" | "polling" | null;
}

const TERMINAL = new Set(["completed", "failed", "cancelled"]);

/** Progression temps réel par WebSocket, avec repli automatique en polling (CDC §9.2). */
export function useDiagnosticProgress(id: string | null): ProgressState {
  const [state, setState] = useState<ProgressState>({
    events: [], progress: 0, status: "idle", currentModule: null, transport: null,
  });

  useEffect(() => {
    if (!id) return;
    let alive = true;
    let close: (() => void) | null = null;
    let timer: ReturnType<typeof setInterval> | null = null;
    setState({ events: [], progress: 0, status: "running", currentModule: null, transport: "websocket" });

    const apply = (ev: ProgressEvent) =>
      setState((s) => ({
        ...s,
        events: [...s.events, ev],
        progress: Math.max(s.progress, ev.progress),
        currentModule: ev.event === "module_started" ? ev.module ?? null : s.currentModule,
        status: ev.event === "diagnostic_completed" ? "completed" : ev.event === "diagnostic_failed" ? "failed" : s.status,
      }));

    const startPolling = () => {
      if (timer || !alive) return;
      setState((s) => ({ ...s, transport: "polling" }));
      timer = setInterval(async () => {
        try {
          const r = await api.diagnostics.events(id);
          if (!alive) return;
          setState((s) => ({
            ...s,
            events: r.events,
            progress: r.progress,
            currentModule: [...r.events].reverse().find((e) => e.event === "module_started")?.module ?? null,
            status: r.status === "completed" ? "completed" : TERMINAL.has(r.status) ? "failed" : "running",
          }));
          if (TERMINAL.has(r.status) && timer) {
            clearInterval(timer);
            timer = null;
          }
        } catch {
          /* nouvel essai au prochain tick */
        }
      }, 1000);
    };

    subscribeProgress(id, apply, (clean) => {
      if (!clean) startPolling();
    })
      .then((c) => {
        if (!alive) c();
        else close = c;
      })
      .catch(startPolling);

    return () => {
      alive = false;
      close?.();
      if (timer) clearInterval(timer);
    };
  }, [id]);

  return state;
}
