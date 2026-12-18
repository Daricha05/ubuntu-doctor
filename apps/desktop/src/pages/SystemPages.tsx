// Écrans Matériel, Performance, Thermique et Sécurité.
import { Fragment } from "react";
import { ArcGauge, CoreGrid, Meter, Spark, Trace } from "../components/charts";
import { FindingCard } from "../components/FindingCard";
import { Card, Disclosure, Empty, ErrorBox, Loading, MeasurementTable, MetricTile, Page } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useT } from "../i18n";
import { api } from "../services/api";
import { formatBytes, formatDate, pick } from "../services/format";
import { useApp } from "../stores/AppContext";
import { useLive } from "../stores/LiveContext";
import type { SystemView } from "../types/api";

function allMeasurements(v: SystemView | undefined) {
  return Object.values(v ?? {}).flatMap((c) => c.measurements);
}

// ------------------------------------------------------------------ Matériel
export function Hardware() {
  const t = useT();
  const { lang } = useApp();
  const hw = useAsync(() => api.system.hardware(), []);
  const d = hw.data;
  const comps = (d?.hardware?.data.components ?? []) as { type: string; properties: Record<string, string>; source: string }[];
  const disks = (d?.storage?.data.disks ?? []) as any[];
  const fss = (d?.storage?.data.filesystems ?? []) as any[];
  const gpus = (d?.gpu?.data.gpus ?? []) as any[];
  const bats = (d?.power?.data.batteries ?? []) as any[];
  const cpu = d?.cpu?.measurements;
  const mem = d?.memory?.measurements;

  return (
    <Page title={t("nav.hardware")} actions={<button className="btn" onClick={hw.reload}>{t("common.refresh")}</button>}>
      {hw.loading && <Loading />}
      <ErrorBox error={hw.error} />
      {d && (
        <>
          <div className="grid grid-2">
            <Card title="Processeur">
              <div className="tiles">
                <MetricTile label="Modèle" m={pick(cpu, "cpu_model")} />
                <MetricTile label="Cœurs" m={pick(cpu, "cpu_cores")} />
                <MetricTile label="Threads" m={pick(cpu, "cpu_threads")} />
                <MetricTile label="Fréquence max" m={pick(cpu, "cpu_freq_max_mhz")} />
              </div>
            </Card>
            <Card title="Mémoire">
              <div className="tiles">
                <MetricTile label="Totale" m={pick(mem, "mem_total_bytes")} />
                <MetricTile label="Disponible" m={pick(mem, "mem_available_bytes")} />
                <MetricTile label="Swap" m={pick(mem, "swap_total_bytes")} />
                <MetricTile label="ECC corrigées" m={pick(mem, "mem_ecc_corrected")} fallback="non exposé" />
              </div>
            </Card>
          </div>
          <Card title="Système, carte mère et firmware">
            {comps.length === 0 && <p className="muted">Informations DMI non exposées (VM, conteneur ou firmware sans SMBIOS).</p>}
            <div className="grid grid-3">
              {comps.map((c) => (
                <div key={c.type} className="subcard">
                  <h3>{c.type}</h3>
                  <dl className="kv">{Object.entries(c.properties).map(([k, v]) => (<Fragment key={k}><dt>{k}</dt><dd>{v}</dd></Fragment>))}</dl>
                  <div className="small muted">{c.source}</div>
                </div>
              ))}
            </div>
          </Card>
          <Card title="Stockage">
            {disks.length === 0 ? <p className="muted">Aucun disque listé.</p> : (
              <div className="table-wrap"><table className="table">
                <thead><tr><th>Disque</th><th>Modèle</th><th>Type</th><th>Taille</th><th>Transport</th><th>SMART</th></tr></thead>
                <tbody>{disks.map((x) => (
                  <tr key={x.name}><td>{x.name}</td><td>{x.model ?? "—"}</td><td>{x.kind}</td><td>{formatBytes(x.size_bytes, lang)}</td>
                    <td>{x.transport ?? "—"}</td><td>{x.smart ? (x.smart.smart_overall_passed === false ? "échec" : "lu") : "non lu"}</td></tr>
                ))}</tbody>
              </table></div>
            )}
            {fss.length > 0 && (
              <div className="table-wrap"><table className="table">
                <thead><tr><th>Montage</th><th>Type</th><th>Taille</th><th>Libre</th></tr></thead>
                <tbody>{fss.map((f) => (
                  <tr key={f.mountpoint}><td>{f.mountpoint}</td><td>{f.fstype}{f.readonly ? " (ro)" : ""}</td>
                    <td>{formatBytes(f.total_bytes, lang)}</td><td>{formatBytes(f.free_bytes, lang)} ({f.free_pct} %)</td></tr>
                ))}</tbody>
              </table></div>
            )}
          </Card>
          <div className="grid grid-2">
            <Card title="GPU et affichage">
              {gpus.length === 0 && <p className="muted">{(d.gpu?.measurements[0]?.quality) ?? "Aucun GPU exposé."}</p>}
              <ul>{gpus.map((g) => <li key={g.card}>{g.card} · {g.vendor ?? "?"} · pilote {g.driver ?? "aucun"}</li>)}</ul>
              {(d.gpu?.data.pci_display_devices ?? []).map((n: string) => <div key={n} className="small">{n}</div>)}
            </Card>
            <Card title="Alimentation et batterie">
              {bats.length === 0 && <p className="muted">Aucune batterie exposée. Les tensions et courants ne sont généralement pas mesurables par le système.</p>}
              {bats.map((b) => (
                <dl className="kv" key={b.name}>
                  <dt>batterie</dt><dd>{b.name} {b.model ?? ""}</dd>
                  <dt>état</dt><dd>{b.status ?? "—"}</dd>
                  <dt>charge</dt><dd>{b.capacity_pct ?? "—"} %</dd>
                  <dt>santé</dt><dd>{b.health_pct ?? "non exposée"}{b.health_pct ? " %" : ""}</dd>
                  <dt>cycles</dt><dd>{b.cycles ?? "—"}</dd>
                </dl>
              ))}
            </Card>
          </div>
          <Card title="Périphériques">
            <Disclosure label={`PCI (${(d.hardware?.data.pci_devices ?? []).length})`}>
              <ul className="small">{(d.hardware?.data.pci_devices ?? []).map((p: any) => <li key={p.slot}>{p.slot} · {p.class} · {p.vendor} {p.device}</li>)}</ul>
            </Disclosure>
            <Disclosure label={`USB (${(d.hardware?.data.usb_devices ?? []).length})`}>
              <ul className="small">{(d.hardware?.data.usb_devices ?? []).map((u: string, i: number) => <li key={i}>{u}</li>)}</ul>
            </Disclosure>
          </Card>
          <Card title={t("common.technical")}>
            <Disclosure label="Toutes les mesures, sources et limites"><MeasurementTable ms={allMeasurements(d)} /></Disclosure>
          </Card>
        </>
      )}
    </Page>
  );
}

// ------------------------------------------------------------------ Performance
export function Performance() {
  const t = useT();
  const { lang } = useApp();
  const { latest: live, samples, coreHistory } = useLive();
  const p = useAsync(() => api.system.processes(), []);
  const perf = p.data?.performance;
  const memRows = (perf?.data.top_memory ?? []) as { pid: number; name: string; cpu_pct: number; rss_bytes: number }[];
  const total = live?.memory.total_bytes ?? 1;
  const last = samples[samples.length - 1];
  return (
    <Page title={t("nav.performance")} actions={<button className="btn" onClick={p.reload}>{t("common.refresh")}</button>}>
      <div className="gauges-row">
        <ArcGauge label="Processeur" value={last?.cpu ?? null} unit="%" color="var(--v-cpu)" warn={75} crit={90} />
        <ArcGauge label="Mémoire" value={last?.mem ?? null} unit="%" color="var(--v-mem)" warn={80} crit={92} />
        <ArcGauge label="Swap" value={last?.swap ?? null} unit="%" color="var(--v-temp)" warn={50} crit={80} />
        <ArcGauge label="Attente disque" value={last?.iowait ?? null} unit="%" color="var(--v-io)" warn={15} crit={30} />
        <ArcGauge label="Charge / threads" value={live ? live.cpu.load_ratio * 100 : null} max={200} unit="% (1 min)" color="var(--v-net)" warn={100} crit={150} />
      </div>
      <div className="monitor-grid">
        <section className="panel span-2">
          <header className="panel-head"><h2>Utilisation par cœur</h2><span className="small muted">{live?.cpu.threads ?? "—"} threads · charge {live?.cpu.load.join(" / ")}</span></header>
          <CoreGrid history={coreHistory} columns={60} />
        </section>
        <section className="panel">
          <header className="panel-head"><h2>Processus actifs</h2><span className="small muted">{live?.process_count ?? "—"} au total</span></header>
          <table className="table proc">
            <tbody>{(live?.top_processes ?? []).map((r) => (
              <tr key={r.pid}><td className="proc-name">{r.name}<span className="muted small"> {r.pid}</span></td>
                <td className="proc-bar"><Meter value={r.cpu_pct} max={100 * (live?.cpu.threads ?? 1)} color="var(--v-cpu)" /></td>
                <td className="num">{r.cpu_pct.toFixed(0)} %</td></tr>
            ))}</tbody>
          </table>
        </section>
        <section className="panel span-2">
          <header className="panel-head"><h2>Entrées / sorties disque</h2>
            <span className="legend"><i style={{ background: "var(--v-disk)" }} />écriture <i style={{ background: "var(--v-mem)" }} />lecture</span></header>
          <Trace ariaLabel="Débit disque" height={130} format={(v) => `${formatBytes(v, lang)}/s`}
            series={[{ values: samples.map((x) => x.write), color: "var(--v-disk)", label: "écriture" },
              { values: samples.map((x) => x.read), color: "var(--v-mem)", label: "lecture", fill: false }]} />
        </section>
        <section className="panel">
          <header className="panel-head"><h2>Plus gros consommateurs de mémoire</h2></header>
          {p.loading && !p.data && <Loading />}
          <ErrorBox error={p.error} />
          <table className="table proc">
            <tbody>{memRows.slice(0, 8).map((r) => (
              <tr key={r.pid}><td className="proc-name">{r.name}</td>
                <td className="proc-bar"><Meter value={r.rss_bytes} max={total} color="var(--v-mem)" /></td>
                <td className="num">{formatBytes(r.rss_bytes, lang)}</td></tr>
            ))}</tbody>
          </table>
        </section>
      </div>
      <p className="small muted">Mise à jour toutes les 2 s. Les optimisations proposées passent par le centre de réparation.</p>
    </Page>
  );
}

// ------------------------------------------------------------------ Thermique
function Sparkline({ points }: { points: { value: number; recorded_at: string }[] }) {
  if (points.length < 2) return <p className="small muted">Au moins deux diagnostics sont nécessaires pour une tendance.</p>;
  return <Spark values={points.map((p) => p.value)} color="var(--v-temp)" height={50} />;
}

export function Thermal() {
  const t = useT();
  const { latest: live, samples } = useLive();
  const hist = useAsync(() => api.history.metric("temperature"), []);
  const sensors = live?.thermal.sensors ?? [];
  const fans = live?.thermal.fans ?? [];
  const byComp = new Map<string, { value: number; recorded_at: string }[]>();
  (hist.data ?? []).forEach((p) => byComp.set(p.component, [...(byComp.get(p.component) ?? []), p]));
  const cpuCrit = sensors.find((s) => s.domain === "cpu" && s.critical)?.critical ?? 100;

  return (
    <Page title={t("nav.thermal")}>
      {live && sensors.length === 0 && (
        <div className="alert alert-warn">
          Aucun capteur de température exposé : la surchauffe ne peut pas être évaluée. Cette absence n'est jamais interprétée comme une température normale.
        </div>
      )}
      {sensors.length > 0 && (
        <section className="panel">
          <header className="panel-head"><h2>Température processeur</h2><span className="small muted">seuil critique déclaré : {cpuCrit} °C</span></header>
          <Trace ariaLabel="Température CPU sur 3 minutes" height={150} min={20} max={Math.max(cpuCrit, 60)}
            threshold={{ value: cpuCrit - 10, label: `${cpuCrit - 10} °C` }} format={(v) => `${v.toFixed(0)} °C`}
            series={[{ values: samples.map((s) => s.temp), color: "var(--v-temp)", label: "CPU max" }]} />
        </section>
      )}
      <div className="gauges-row wrap">
        {sensors.map((x) => (
          <ArcGauge key={`${x.chip}${x.label}`} label={`${x.label} · ${x.chip}`} value={x.value} unit="°C"
            max={x.critical ?? 110} warn={x.high ?? (x.critical ? x.critical - 15 : 80)} crit={x.critical ?? 95}
            color={x.domain === "gpu" ? "var(--v-net)" : x.domain === "storage" ? "var(--v-disk)" : "var(--v-temp)"} size={124} />
        ))}
      </div>
      <div className="monitor-grid">
        <section className="panel">
          <header className="panel-head"><h2>Ventilateurs</h2></header>
          {fans.length === 0 ? <p className="muted">Aucun ventilateur exposé par le matériel.</p> : (
            <ul className="fan-list">{fans.map((f) => <li key={`${f.chip}${f.label}`}><span>{f.label}</span><b>{f.rpm} tr/min</b></li>)}</ul>
          )}
        </section>
        <section className="panel span-2">
          <header className="panel-head"><h2>Tendance entre diagnostics</h2></header>
          {[...byComp.entries()].filter(([c]) => c.startsWith("cpu:")).slice(0, 3).map(([c, pts]) => (
            <div key={c}><div className="small muted">{c}</div><Sparkline points={pts} /></div>
          ))}
          {byComp.size === 0 && <p className="small muted">Pas encore d'historique de température.</p>}
        </section>
      </div>
    </Page>
  );
}

// ------------------------------------------------------------------ Sécurité
export function Security() {
  const t = useT();
  const { latest, lang, setActiveDiagnostic } = useApp();
  const findings = useAsync(() => api.diagnostics.findings(latest!.id, { module: "security" }), [latest?.id], !!latest);
  const data = useAsync(() => api.diagnostics.modulesData(latest!.id), [latest?.id], !!latest);
  const listening = (data.data?.security?.listening ?? []) as { proto: string; port: string; scope: string }[];
  const audit = async () => {
    const r = await api.diagnostics.full({ modules: ["security", "network", "system"], test_level: "standard" });
    setActiveDiagnostic(r.diagnostic_id);
  };
  return (
    <Page title={t("nav.security")} actions={<button className="btn btn-primary" onClick={audit}>Lancer un audit sécurité</button>}>
      <div className="alert alert-info">
        Observations de base uniquement : ce n'est ni un audit réglementaire ni une garantie de sécurité.
      </div>
      {latest && <p className="small muted">Session du {formatDate(latest.completed_at, lang)}</p>}
      {findings.loading && <Loading />}
      {findings.data && findings.data.length === 0 && (
        <Empty>Aucun constat de sécurité dans la dernière session{latest?.profile === "quick" ? " (le profil rapide n'inclut pas la sécurité)" : ""}.</Empty>
      )}
      <div className="stack">{findings.data?.map((f) => <FindingCard key={f.uid ?? f.id} finding={f} />)}</div>
      <Card title="Ports en écoute">
        {listening.length === 0 ? <p className="muted">Non collecté dans cette session.</p> : (
          <div className="table-wrap"><table className="table">
            <thead><tr><th>Protocole</th><th>Port</th><th>Exposition</th></tr></thead>
            <tbody>{listening.map((s, i) => (
              <tr key={i}><td>{s.proto}</td><td>{s.port}</td><td>{s.scope === "loopback" ? "locale uniquement" : s.scope === "all" ? "toutes interfaces" : "interface précise"}</td></tr>
            ))}</tbody>
          </table></div>
        )}
      </Card>
    </Page>
  );
}
