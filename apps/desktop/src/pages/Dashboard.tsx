import { Link, useNavigate } from "react-router-dom";
import { CoreGrid, HealthRing, Spark, Trace, VITAL_VAR, type Vital } from "../components/charts";
import { FindingCard } from "../components/FindingCard";
import { Page } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useT } from "../i18n";
import { api } from "../services/api";
import { formatBytes, formatDate } from "../services/format";
import { useApp } from "../stores/AppContext";
import { useLive, type LiveSample } from "../stores/LiveContext";
import type { Severity } from "../types/api";

const PRIORITY: Severity[] = ["critical", "high", "medium"];

export function splitBytes(v: number, lang: "fr" | "en" = "fr"): [string, string] {
  const s = formatBytes(v, lang);
  const i = s.lastIndexOf(" ");
  return [s.slice(0, i), s.slice(i + 1)];
}

export const rateFmt = (v: number) => `${formatBytes(v)}/s`;

function VitalTile({ vital, label, value, unit, sub, values, max, alarm }: {
  vital: Vital; label: string; value: string; unit?: string; sub?: string; values: (number | null)[]; max?: number; alarm?: boolean;
}) {
  return (
    <div className={`vital vital-${vital} ${alarm ? "alarm" : ""}`}>
      <div className="vital-head">
        <span className="vital-label">{label}</span>
        {sub && <span className="vital-sub">{sub}</span>}
      </div>
      <div className="vital-value">{value}<small>{unit}</small></div>
      <Spark values={values} color={VITAL_VAR[vital]} max={max} />
    </div>
  );
}

const pick = (s: LiveSample[], k: keyof LiveSample) => s.map((x) => x[k] as number | null);

export default function Dashboard() {
  const t = useT();
  const nav = useNavigate();
  const { latest, lang, setActiveDiagnostic, online, activeDiagnostic } = useApp();
  const { latest: live, samples, coreHistory } = useLive();
  const detail = useAsync(() => api.diagnostics.get(latest!.id), [latest?.id], !!latest);

  const start = async (kind: "quick" | "full") => {
    const r = kind === "quick" ? await api.diagnostics.quick({}) : await api.diagnostics.full({ test_level: "standard" });
    setActiveDiagnostic(r.diagnostic_id);
    nav("/diagnostics");
  };

  const alerts = (detail.data?.findings ?? []).filter((f) => PRIORITY.includes(f.severity) && f.status === "open").slice(0, 4);
  const last = samples[samples.length - 1];
  const temp = live?.thermal.cpu_max ?? null;
  const tempCrit = live?.thermal.sensors.find((s) => s.domain === "cpu" && s.critical)?.critical ?? 100;
  const memUsedBytes = live ? live.memory.total_bytes - live.memory.available_bytes : null;

  return (
    <Page
      title={t("nav.dashboard")}
      actions={
        <>
          <button className="btn btn-primary" onClick={() => start("quick")} disabled={!online || !!activeDiagnostic}>{t("dash.quick")}</button>
          <button className="btn" onClick={() => start("full")} disabled={!online || !!activeDiagnostic}>{t("dash.full")}</button>
        </>
      }
    >
      <section className="vitals" aria-label="Signes vitaux en direct">
        <VitalTile vital="cpu" label="Processeur" value={last?.cpu != null ? last.cpu.toFixed(0) : "—"} unit="%"
          sub={live?.cpu.freq_mhz ? `${(live.cpu.freq_mhz / 1000).toFixed(2)} GHz` : undefined}
          values={pick(samples, "cpu")} max={100} alarm={(last?.cpu ?? 0) > 90} />
        <VitalTile vital="mem" label="Mémoire" value={last ? last.mem.toFixed(0) : "—"} unit="%"
          sub={memUsedBytes != null ? `${formatBytes(memUsedBytes, lang)} / ${formatBytes(live!.memory.total_bytes, lang)}` : undefined}
          values={pick(samples, "mem")} max={100} alarm={(last?.mem ?? 0) > 92} />
        <VitalTile vital="temp" label="Température" value={temp != null ? temp.toFixed(0) : "—"} unit={temp != null ? "°C" : ""}
          sub={temp == null ? "sans capteur" : `max ${tempCrit} °C`} values={pick(samples, "temp")} max={tempCrit}
          alarm={temp != null && temp >= tempCrit - 10} />
        <VitalTile vital="net" label="Réseau ↓" value={last?.rx != null ? splitBytes(last.rx, lang)[0] : "—"} unit={last?.rx != null ? `${splitBytes(last.rx, lang)[1]}/s` : ""}
          sub={last?.tx != null ? `↑ ${formatBytes(last.tx, lang)}/s` : undefined} values={pick(samples, "rx")} />
        <VitalTile vital="disk" label="Disque" value={live?.disk.root_used_pct != null ? live.disk.root_used_pct.toFixed(0) : "—"} unit="% plein"
          sub={last?.write != null ? `écriture ${formatBytes(last.write, lang)}/s` : undefined} values={pick(samples, "write")}
          alarm={(live?.disk.root_used_pct ?? 0) > 90} />
        <VitalTile vital="bat" label="Batterie" value={live?.battery ? live.battery.percent.toFixed(0) : "—"} unit={live?.battery ? "%" : ""}
          sub={live?.battery ? (live.battery.plugged ? "sur secteur" : "sur batterie") : "secteur uniquement"} values={pick(samples, "battery")} max={100} />
      </section>

      <div className="monitor-grid">
        <section className="panel span-2">
          <header className="panel-head">
            <h2>Charge processeur</h2>
            <span className="legend"><i style={{ background: "var(--v-cpu)" }} />utilisation <i style={{ background: "var(--v-io)" }} />attente disque</span>
          </header>
          <Trace ariaLabel="Utilisation CPU sur 3 minutes" height={150} max={100} format={(v) => `${v.toFixed(0)} %`}
            threshold={{ value: 90, label: "90 %" }}
            series={[{ values: pick(samples, "cpu"), color: "var(--v-cpu)", label: "CPU" },
              { values: pick(samples, "iowait"), color: "var(--v-io)", label: "attente E/S", fill: false }]} />
          <h3 className="sub-title">Cœurs logiques</h3>
          <CoreGrid history={coreHistory} />
        </section>

        <section className="panel">
          <header className="panel-head">
            <h2>Santé</h2>
            {latest && <Link to="/findings" className="small">constats</Link>}
          </header>
          {!latest && (
            <div className="empty-health">
              <p>Aucun diagnostic encore. Le score apparaît après la première analyse.</p>
              <button className="btn btn-primary" onClick={() => start("quick")} disabled={!online}>{t("dash.quick")}</button>
            </div>
          )}
          {latest && (
            <>
              <div className="health">
                <HealthRing value={latest.score?.value ?? null} domains={latest.score?.domains ?? []} />
                <ul className="domains">
                  {(latest.score?.domains ?? []).map((d) => (
                    <li key={d.domain} className={d.evaluated ? "" : "not-eval"}>
                      <span>{d.domain.replace("_", " & ")}</span>
                      <span>{d.evaluated ? `${d.score}${d.partial ? "*" : ""}` : "non évalué"}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <div className="counts">
                {(["critical", "high", "medium", "low", "info"] as Severity[]).map((s) => (
                  <span key={s} className={`count-pill sev-${s}`}><b>{latest.counts[s] ?? 0}</b> {t(`sev.${s}`)}</span>
                ))}
              </div>
              <p className="small muted">
                {formatDate(latest.completed_at, lang)}, profil {latest.profile}. Couverture {Math.round((latest.score?.coverage ?? 0) * 100)} %.
                {" "}{t("score.explain")}
              </p>
            </>
          )}
        </section>

        <section className="panel">
          <header className="panel-head">
            <h2>Mémoire</h2>
            <span className="legend"><i style={{ background: "var(--v-mem)" }} />RAM <i style={{ background: "var(--v-temp)" }} />swap</span>
          </header>
          <Trace ariaLabel="Mémoire utilisée sur 3 minutes" height={110} max={100} format={(v) => `${v.toFixed(0)} %`}
            series={[{ values: pick(samples, "mem"), color: "var(--v-mem)", label: "RAM" },
              { values: pick(samples, "swap"), color: "var(--v-temp)", label: "swap", fill: false }]} />
        </section>
        <section className="panel">
          <header className="panel-head">
            <h2>Réseau</h2>
            <span className="legend"><i style={{ background: "var(--v-net)" }} />reçu <i style={{ background: "var(--v-cpu)" }} />envoyé</span>
          </header>
          <Trace ariaLabel="Débit réseau sur 3 minutes" height={110} format={rateFmt}
            series={[{ values: pick(samples, "rx"), color: "var(--v-net)", label: "reçu" },
              { values: pick(samples, "tx"), color: "var(--v-cpu)", label: "envoyé", fill: false }]} />
        </section>
        <section className="panel">
          <header className="panel-head">
            <h2>Disque</h2>
            <span className="legend"><i style={{ background: "var(--v-disk)" }} />écriture <i style={{ background: "var(--v-mem)" }} />lecture</span>
          </header>
          <Trace ariaLabel="Débit disque sur 3 minutes" height={110} format={rateFmt}
            series={[{ values: pick(samples, "write"), color: "var(--v-disk)", label: "écriture" },
              { values: pick(samples, "read"), color: "var(--v-mem)", label: "lecture", fill: false }]} />
        </section>

        <section className="panel span-3">
          <header className="panel-head">
            <h2>{t("dash.alerts")}</h2>
            {latest && <Link to="/findings" className="small">tous les constats</Link>}
          </header>
          {!latest && <p className="muted">Les alertes apparaissent après un diagnostic.</p>}
          {latest && alerts.length === 0 && <p className="ok-text">{t("dash.noAlerts")}</p>}
          <div className="alert-grid">{alerts.map((f) => <FindingCard key={f.uid ?? f.id} finding={f} compact />)}</div>
          {latest && (
            <div className="module-strip" aria-label="Couverture des modules">
              {latest.modules.map((m) => (
                <span key={m.module} className={`chip mod-${m.status}`} title={m.errors.join("\n") || `${Math.round(m.coverage * 100)} % des mesures obtenues`}>
                  {m.module}
                </span>
              ))}
            </div>
          )}
        </section>
      </div>
    </Page>
  );
}
