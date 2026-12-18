import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { LangContext, type Lang } from "../i18n";
import { api } from "../services/api";
import type { AppSettings, DiagnosticSummary } from "../types/api";

interface AppState {
  settings: AppSettings | null;
  online: boolean | null;
  latest: DiagnosticSummary | null;
  activeDiagnostic: string | null;
  setActiveDiagnostic: (id: string | null) => void;
  refreshLatest: () => Promise<void>;
  saveSettings: (s: Partial<AppSettings> & { cloud_api_key?: string }) => Promise<AppSettings>;
  lang: Lang;
}

const Ctx = createContext<AppState | null>(null);

export function AppProvider({ children }: { children: ReactNode }) {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [online, setOnline] = useState<boolean | null>(null);
  const [latest, setLatest] = useState<DiagnosticSummary | null>(null);
  const [activeDiagnostic, setActiveDiagnostic] = useState<string | null>(null);

  const refreshLatest = useCallback(async () => {
    try {
      setLatest(await api.diagnostics.latest());
    } catch {
      /* ignoré : l'état hors ligne est géré ailleurs */
    }
  }, []);

  useEffect(() => {
    let stop = false;
    const boot = async () => {
      try {
        await api.health();
        if (stop) return;
        setOnline(true);
        setSettings(await api.settings.get());
        await refreshLatest();
      } catch {
        if (!stop) {
          setOnline(false);
          setTimeout(boot, 2000);
        }
      }
    };
    boot();
    return () => {
      stop = true;
    };
  }, [refreshLatest]);

  // Thème : clair / sombre / système
  useEffect(() => {
    const theme = settings?.theme ?? "dark";
    const mq = window.matchMedia?.("(prefers-color-scheme: dark)");
    const apply = () => {
      const dark = theme === "dark" || (theme === "system" && !!mq?.matches);
      document.documentElement.dataset.theme = dark ? "dark" : "light";
    };
    apply();
    mq?.addEventListener?.("change", apply);
    return () => mq?.removeEventListener?.("change", apply);
  }, [settings?.theme]);

  const lang: Lang = settings?.language ?? "fr";
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const saveSettings = useCallback(async (s: Partial<AppSettings> & { cloud_api_key?: string }) => {
    const res = await api.settings.put(s);
    setSettings(res);
    return res;
  }, []);

  const value = useMemo<AppState>(
    () => ({ settings, online, latest, activeDiagnostic, setActiveDiagnostic, refreshLatest, saveSettings, lang }),
    [settings, online, latest, activeDiagnostic, refreshLatest, saveSettings, lang],
  );
  return (
    <Ctx.Provider value={value}>
      <LangContext.Provider value={lang}>{children}</LangContext.Provider>
    </Ctx.Provider>
  );
}

export function useApp(): AppState {
  const v = useContext(Ctx);
  if (!v) throw new Error("useApp hors AppProvider");
  return v;
}
