// Flux temps réel partagé par tous les écrans : un seul sondage, un historique commun.
import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { api } from "../services/api";
import type { LiveSnapshot } from "../types/api";

export const LIVE_INTERVAL_MS = 2000;
export const LIVE_WINDOW = 90; // 90 × 2 s = 3 minutes

export interface LiveSample {
  ts: number;
  cpu: number | null;
  iowait: number;
  mem: number;
  swap: number;
  temp: number | null;
  rx: number | null; // octets/s
  tx: number | null;
  read: number | null;
  write: number | null;
  battery: number | null;
}

interface LiveState {
  latest: LiveSnapshot | null;
  samples: LiveSample[];
  coreHistory: number[][]; // [échantillon][cœur]
  error: boolean;
}

const Ctx = createContext<LiveState>({ latest: null, samples: [], coreHistory: [], error: false });

function rate(cur: number | null, prev: number | null | undefined, dt: number): number | null {
  if (cur == null || prev == null || dt <= 0 || cur < prev) return null;
  return (cur - prev) / dt;
}

export function LiveProvider({ enabled, children }: { enabled: boolean; children: ReactNode }) {
  const [state, setState] = useState<LiveState>({ latest: null, samples: [], coreHistory: [], error: false });
  const prev = useRef<LiveSnapshot | null>(null);

  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    const tick = async () => {
      if (document.visibilityState === "visible") {
        try {
          const s = await api.system.live();
          if (!alive) return;
          const p = prev.current;
          const dt = p ? (s.ts - p.ts) / 1000 : 0;
          const sample: LiveSample = {
            ts: s.ts,
            cpu: s.cpu.total_pct,
            iowait: s.cpu.iowait_pct,
            mem: s.memory.used_pct,
            swap: s.memory.swap_used_pct,
            temp: s.thermal.cpu_max,
            rx: rate(s.network.rx_bytes, p?.network.rx_bytes, dt),
            tx: rate(s.network.tx_bytes, p?.network.tx_bytes, dt),
            read: rate(s.disk.read_bytes, p?.disk.read_bytes, dt),
            write: rate(s.disk.write_bytes, p?.disk.write_bytes, dt),
            battery: s.battery?.percent ?? null,
          };
          prev.current = s;
          setState((st) => ({
            latest: s,
            samples: [...st.samples, sample].slice(-LIVE_WINDOW),
            coreHistory: [...st.coreHistory, s.cpu.per_core_pct].slice(-LIVE_WINDOW),
            error: false,
          }));
        } catch {
          if (alive) setState((st) => ({ ...st, error: true }));
        }
      }
      if (alive) timer = setTimeout(tick, LIVE_INTERVAL_MS);
    };
    tick();
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [enabled]);

  return <Ctx.Provider value={state}>{children}</Ctx.Provider>;
}

export function useLive(): LiveState {
  return useContext(Ctx);
}
