import { useState } from "react";
import { Link } from "react-router-dom";
import { Card, ConfirmDialog, Empty, ErrorBox, Loading, Page, ScoreGauge, SeverityBadge } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useT } from "../i18n";
import { api } from "../services/api";
import { formatDate } from "../services/format";
import { useApp } from "../stores/AppContext";
import type { CompareResult, Severity } from "../types/api";

const SEVS: Severity[] = ["critical", "high", "medium", "low", "info"];

export function History() {
  const t = useT();
  const { lang, refreshLatest } = useApp();
  const list = useAsync(() => api.history.list(100), []);
  const [sel, setSel] = useState<string[]>([]);
  const [cmp, setCmp] = useState<CompareResult | null>(null);
  const [toDelete, setToDelete] = useState<string | null>(null);

  const toggle = (id: string) => setSel((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id].slice(-2)));
  const compare = async () => {
    const items = (list.data ?? []).filter((s) => sel.includes(s.id)).sort((a, b) => (a.started_at ?? "").localeCompare(b.started_at ?? ""));
    if (items.length === 2) setCmp(await api.history.compare(items[0].id, items[1].id));
  };

  return (
    <Page title={t("nav.history")} actions={<button className="btn btn-primary" disabled={sel.length !== 2} onClick={compare}>{t("history.compare")}</button>}>
      {list.loading && <Loading />}
      <ErrorBox error={list.error} />
      {list.data?.length === 0 && <Empty>{t("dash.never")}</Empty>}
      {!!list.data?.length && (
        <div className="table-wrap"><table className="table">
          <thead><tr><th></th><th>Date</th><th>Profil</th><th>État</th><th>Score</th><th>Couverture</th><th>Constats</th><th>Règles</th><th></th></tr></thead>
          <tbody>{list.data.map((s) => (
            <tr key={s.id}>
              <td><input type="checkbox" aria-label={`sélectionner ${s.id}`} checked={sel.includes(s.id)} onChange={() => toggle(s.id)} /></td>
              <td><Link to={`/findings?id=${s.id}`}>{formatDate(s.started_at, lang)}</Link></td>
              <td>{s.profile}</td>
              <td>{s.status}</td>
              <td>{s.score?.value ?? "—"}</td>
              <td>{s.score ? `${Math.round(s.score.coverage * 100)} %` : "—"}</td>
              <td className="counts-inline">{SEVS.filter((v) => s.counts[v]).map((v) => <span key={v}><SeverityBadge severity={v} /> {s.counts[v]}</span>)}</td>
              <td className="small">{s.ruleset_version}</td>
              <td><button className="btn btn-sm" onClick={() => setToDelete(s.id)}>{t("history.delete")}</button></td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
      {cmp && (
        <Card title={`${t("history.compare")} : ${cmp.score_before ?? "—"} → ${cmp.score_after ?? "—"}`}>
          <div className="grid grid-3">
            <div><h3>{t("history.resolved")} ({cmp.resolved.length})</h3><ul>{cmp.resolved.map((f) => <li key={f.id}><SeverityBadge severity={f.severity} /> {f.title}</li>)}</ul></div>
            <div><h3>{t("history.new")} ({cmp.new.length})</h3><ul>{cmp.new.map((f) => <li key={f.id}><SeverityBadge severity={f.severity} /> {f.title}</li>)}</ul></div>
            <div><h3>{t("history.persisting")} ({cmp.persisting.length})</h3><ul className="small">{cmp.persisting.map((id) => <li key={id}><code>{id}</code></li>)}</ul></div>
          </div>
          {cmp.changed.length > 0 && <p className="small">Gravité/confiance modifiées : {cmp.changed.map((c) => c.id).join(", ")}</p>}
        </Card>
      )}
      <ConfirmDialog open={!!toDelete} title={t("history.delete")} onCancel={() => setToDelete(null)}
        onConfirm={async () => { await api.history.remove(toDelete!); setToDelete(null); list.reload(); refreshLatest(); }}>
        <p>La session et ses rapports locaux seront supprimés.</p>
      </ConfirmDialog>
    </Page>
  );
}

export function Reports() {
  const t = useT();
  const { lang, latest } = useApp();
  const list = useAsync(() => api.history.list(50), []);
  const [sid, setSid] = useState<string | null>(latest?.id ?? null);
  const detail = useAsync(() => api.diagnostics.get(sid!), [sid], !!sid);
  const [error, setError] = useState<Error>();
  const wrap = (fn: () => Promise<void>) => async () => {
    setError(undefined);
    try { await fn(); } catch (e) { setError(e as Error); }
  };
  return (
    <Page title={t("nav.reports")}>
      <Card>
        <div className="filters">
          <label className="field-inline">
            session
            <select value={sid ?? ""} onChange={(e) => setSid(e.target.value)}>
              {(list.data ?? []).filter((s) => s.status === "completed").map((s) => (
                <option key={s.id} value={s.id}>{formatDate(s.completed_at, lang)} · {s.profile}</option>
              ))}
            </select>
          </label>
          <button className="btn btn-primary" disabled={!sid} onClick={wrap(() => api.reports.downloadPdf(sid!))}>{t("reports.pdf")}</button>
          <button className="btn" disabled={!sid} onClick={wrap(() => api.reports.downloadJson(sid!))}>{t("reports.json")}</button>
        </div>
        <ErrorBox error={error} />
        <p className="small muted">Les rapports restent sur cette machine. Le partage est toujours une action volontaire.</p>
      </Card>
      {detail.data && (
        <Card title="Aperçu">
          <ScoreGauge score={detail.data.score} />
          <dl className="kv">
            <dt>Système</dt><dd>{detail.data.system.os ?? "—"} · {detail.data.system.kernel ?? ""}</dd>
            <dt>Processeur</dt><dd>{detail.data.system.cpu ?? "—"}</dd>
            <dt>Versions</dt><dd>moteur {detail.data.engine_version} · règles {detail.data.ruleset_version} · {detail.data.score?.formula_version}</dd>
            <dt>Constats</dt><dd>{detail.data.findings.length}</dd>
          </dl>
          <ul>{detail.data.findings.slice(0, 10).map((f) => <li key={f.id}><SeverityBadge severity={f.severity} /> {f.title}</li>)}</ul>
        </Card>
      )}
    </Page>
  );
}
