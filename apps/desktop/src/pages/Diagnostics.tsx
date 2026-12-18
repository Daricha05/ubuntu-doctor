import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Card, ErrorBox, Page, ProgressBar } from "../components/ui";
import { useDiagnosticProgress } from "../hooks/useDiagnosticProgress";
import { useT, type TKey } from "../i18n";
import { api } from "../services/api";
import { useApp } from "../stores/AppContext";
import type { ModuleName, Profile } from "../types/api";

const ALL_MODULES: ModuleName[] = ["hardware", "cpu", "memory", "storage", "gpu", "thermal", "power", "system", "logs",
  "network", "security", "performance"];

export default function Diagnostics() {
  const t = useT();
  const { settings, activeDiagnostic, setActiveDiagnostic, refreshLatest } = useApp();
  const [profile, setProfile] = useState<Profile>(settings?.diagnostics.default_profile ?? "standard");
  const [modules, setModules] = useState<Set<ModuleName>>(new Set(ALL_MODULES));
  const [includeAi, setIncludeAi] = useState(false);
  const [error, setError] = useState<Error>();
  const [finished, setFinished] = useState<string | null>(null);
  const progress = useDiagnosticProgress(activeDiagnostic);

  useEffect(() => {
    if (activeDiagnostic && (progress.status === "completed" || progress.status === "failed")) {
      setFinished(activeDiagnostic);
      setActiveDiagnostic(null);
      refreshLatest();
    }
  }, [progress.status, activeDiagnostic, setActiveDiagnostic, refreshLatest]);

  const toggle = (m: ModuleName) =>
    setModules((s) => {
      const n = new Set(s);
      n.has(m) ? n.delete(m) : n.add(m);
      return n;
    });

  const start = async () => {
    setError(undefined);
    setFinished(null);
    try {
      const req = { modules: modules.size === ALL_MODULES.length ? null : [...modules], include_ai: includeAi, test_level: profile };
      const r = profile === "quick" ? await api.diagnostics.quick(req) : await api.diagnostics.full(req);
      setActiveDiagnostic(r.diagnostic_id);
    } catch (e) {
      setError(e as Error);
    }
  };

  const aiOff = settings?.ai.provider === "disabled";

  return (
    <Page title={t("nav.diagnostics")}>
      {!activeDiagnostic && (
        <Card title={t("diag.profile")}>
          <div className="choices" role="radiogroup" aria-label={t("diag.profile")}>
            {(["quick", "standard", "deep"] as Profile[]).map((p) => (
              <label key={p} className={`choice ${profile === p ? "selected" : ""}`}>
                <input type="radio" name="profile" value={p} checked={profile === p} onChange={() => setProfile(p)} />
                <strong>{t(`diag.${p}` as TKey)}</strong>
                <span className="small muted">{t(`diag.${p}Desc` as TKey)}</span>
              </label>
            ))}
          </div>
          {profile === "deep" && <div className="alert alert-warn">{t("diag.deepWarn")}</div>}
          <h3>{t("diag.modules")}</h3>
          <div className="checks">
            {ALL_MODULES.map((m) => (
              <label key={m} className="check">
                <input type="checkbox" checked={modules.has(m)} onChange={() => toggle(m)} /> {m}
              </label>
            ))}
          </div>
          <label className="check">
            <input type="checkbox" checked={includeAi} disabled={aiOff} onChange={(e) => setIncludeAi(e.target.checked)} />
            {t("diag.includeAi")} {aiOff && <span className="small muted">({t("ai.disabled").split(".")[0]})</span>}
          </label>
          <p className="small muted">{t("diag.readOnly")}</p>
          <ErrorBox error={error} />
          <button className="btn btn-primary" onClick={start} disabled={modules.size === 0}>{t("diag.start")}</button>
        </Card>
      )}

      {activeDiagnostic && (
        <Card title={t("diag.running")} aside={<span className="small muted">{progress.transport}</span>}>
          <ProgressBar value={progress.progress} label={t("diag.running")} />
          <p>{progress.progress} % {progress.currentModule && <>· <strong>{progress.currentModule}</strong></>}</p>
          <ul className="events" aria-live="polite">
            {progress.events.filter((e) => e.event !== "module_started").slice(-12).map((e, i) => (
              <li key={i}><code>{e.event}</code> {e.module ?? e.finding_id ?? ""} <span className="muted">{e.message ?? ""}</span></li>
            ))}
          </ul>
          <button className="btn btn-danger" onClick={() => api.diagnostics.cancel(activeDiagnostic)}>{t("diag.cancel")}</button>
        </Card>
      )}

      {finished && !activeDiagnostic && (
        <Card title={progress.status === "failed" ? t("diag.failed") : t("diag.done")}>
          <Link className="btn btn-primary" to={`/findings?id=${finished}`}>{t("diag.viewResults")}</Link>
        </Card>
      )}
    </Page>
  );
}
