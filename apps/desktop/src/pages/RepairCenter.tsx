import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { Card, ErrorBox, Loading, Page } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useT } from "../i18n";
import { api } from "../services/api";
import { formatDate } from "../services/format";
import { useApp } from "../stores/AppContext";
import type { RepairPreview, RepairResult } from "../types/api";

/** Prévisualisation → approbation explicite → exécution via Polkit → contrôle post-action (MOD-018). */
export default function RepairCenter() {
  const t = useT();
  const { lang } = useApp();
  const loc = useLocation() as { state?: { action?: string; params?: Record<string, string>; finding?: string } };
  const actions = useAsync(() => api.repair.actions(), []);
  const caps = useAsync(() => api.system.capabilities(), []);
  const log = useAsync(() => api.repair.history(), []);
  const [preview, setPreview] = useState<RepairPreview | null>(null);
  const [approved, setApproved] = useState(false);
  const [result, setResult] = useState<RepairResult | null>(null);
  const [error, setError] = useState<Error>();
  const [days, setDays] = useState("14");

  const doPreview = async (action: string, params: Record<string, string> = {}, finding?: string) => {
    setError(undefined);
    setResult(null);
    setApproved(false);
    try {
      setPreview(await api.repair.preview(action, params, finding));
    } catch (e) {
      setError(e as Error);
    }
  };

  useEffect(() => {
    if (loc.state?.action) doPreview(loc.state.action, loc.state.params ?? {}, loc.state.finding);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const exec = async (approve: boolean, dry = false) => {
    if (!preview) return;
    try {
      setResult(await api.repair.execute(preview.preview_id, approve, dry));
      setPreview(null);
      log.reload();
    } catch (e) {
      setError(e as Error);
    }
  };

  return (
    <Page title={t("repair.title")}>
      <div className="alert alert-info">{t("repair.intro")}</div>
      {caps.data && !caps.data.helper_installed && <div className="alert alert-warn">{t("repair.helperMissing")}</div>}
      {actions.loading && <Loading />}
      <div className="grid grid-3">
        {actions.data?.filter((a) => a.id !== "restart_failed_unit").map((a) => (
          <div key={a.id} className="subcard">
            <div className="small muted">{a.category} · {a.reversible ? "réversible" : "non réversible"}</div>
            <h3>{a.title}</h3>
            <p className="small">{a.description}</p>
            {a.id === "journal_vacuum" && (
              <label className="field-inline small">jours conservés
                <input type="number" min={7} max={90} value={days} onChange={(e) => setDays(e.target.value)} />
              </label>
            )}
            <button className="btn btn-sm" onClick={() => doPreview(a.id, a.id === "journal_vacuum" ? { days } : {})}>{t("repair.preview")}</button>
          </div>
        ))}
      </div>
      <p className="small muted">Le redémarrage d'un service en échec se prépare depuis le constat correspondant.</p>
      <ErrorBox error={error} />

      {preview && (
        <Card title={preview.title} className="preview">
          <p>{preview.description}</p>
          <h4>{t("repair.impacts")}</h4>
          <ul>{preview.impacts.map((i) => <li key={i}>{i}</li>)}</ul>
          {Object.keys(preview.estimated).length > 0 && (
            <dl className="kv">{Object.entries(preview.estimated).map(([k, v]) => <div key={k}><dt>{k.replace(/_/g, " ")}</dt><dd>{v}</dd></div>)}</dl>
          )}
          <h4>{t("repair.command")}</h4>
          <pre className="code">{preview.command_display}</pre>
          <p className="small muted">
            {preview.reversible ? "Action réversible." : "Action non réversible."}
            {preview.requires_privileges && " Une authentification système (Polkit) sera demandée."}
            {` Aperçu valable ${Math.round(preview.expires_in_s / 60)} min.`}
          </p>
          <label className="check"><input type="checkbox" checked={approved} onChange={(e) => setApproved(e.target.checked)} /> {t("repair.approve")}</label>
          <div className="row">
            <button className="btn btn-primary" disabled={!approved} onClick={() => exec(true)}>{t("repair.execute")}</button>
            <button className="btn" disabled={!approved} onClick={() => exec(true, true)}>{t("repair.dryRun")}</button>
            <button className="btn btn-danger" onClick={() => exec(false)}>{t("repair.refuse")}</button>
          </div>
        </Card>
      )}

      {result && (
        <Card title={`Résultat : ${result.status}`}>
          {result.output_redacted && <pre className="code">{result.output_redacted}</pre>}
          {result.post_check && <p className="small">Contrôle post-action : <code>{JSON.stringify(result.post_check)}</code></p>}
        </Card>
      )}

      <Card title={t("repair.history")}>
        {(log.data ?? []).length === 0 ? <p className="muted">{t("common.none")}</p> : (
          <div className="table-wrap"><table className="table">
            <thead><tr><th>Date</th><th>Action</th><th>Paramètres</th><th>État</th><th>Code</th></tr></thead>
            <tbody>{log.data!.map((r) => (
              <tr key={r.id}><td>{formatDate(r.created_at, lang)}</td><td>{r.action_id}</td><td><code>{JSON.stringify(r.params)}</code></td>
                <td>{r.status}</td><td>{r.exit_status ?? "—"}</td></tr>
            ))}</tbody>
          </table></div>
        )}
      </Card>
    </Page>
  );
}
