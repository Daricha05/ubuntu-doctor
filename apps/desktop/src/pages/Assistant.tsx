import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Card, Disclosure, ErrorBox, Page } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useT } from "../i18n";
import { api } from "../services/api";
import { formatDate } from "../services/format";
import { useApp } from "../stores/AppContext";
import type { AIAnalysisResponse, AIPayloadPreview, Audience } from "../types/api";

export default function Assistant() {
  const t = useT();
  const { settings, latest, lang } = useApp();
  const sessions = useAsync(() => api.history.list(20), []);
  const [sid, setSid] = useState<string | null>(latest?.id ?? null);
  const [audience, setAudience] = useState<Audience>(settings?.audience ?? "particulier");
  const [question, setQuestion] = useState("");
  const [consent, setConsent] = useState(false);
  const [preview, setPreview] = useState<AIPayloadPreview | null>(null);
  const [busy, setBusy] = useState(false);
  const [resp, setResp] = useState<AIAnalysisResponse | null>(null);
  const [error, setError] = useState<Error>();
  const detail = useAsync(() => api.diagnostics.get(sid!), [sid], !!sid);
  const past = useAsync(() => api.diagnostics.aiList(sid!), [sid, resp?.id], !!sid);

  useEffect(() => {
    if (!sid && latest) setSid(latest.id);
  }, [latest, sid]);

  const provider = settings?.ai.provider ?? "disabled";
  const titles = new Map((detail.data?.findings ?? []).map((f) => [f.id, f.title]));

  const run = async () => {
    if (!sid) return;
    setBusy(true);
    setError(undefined);
    try {
      setResp(await api.diagnostics.aiAnalysis(sid, audience, question || undefined, consent));
    } catch (e) {
      setError(e as Error);
    } finally {
      setBusy(false);
    }
  };

  const shown = resp ?? past.data?.find((a) => a.status === "ok") ?? null;

  return (
    <Page title={t("ai.title")}>
      {provider === "disabled" && (
        <div className="alert alert-info">{t("ai.disabled")} <Link to="/settings">{t("nav.settings")} →</Link></div>
      )}
      <Card>
        <p className="small muted">{t("ai.note")}</p>
        <div className="filters">
          <label className="field-inline">
            session
            <select value={sid ?? ""} onChange={(e) => { setSid(e.target.value); setResp(null); }}>
              {(sessions.data ?? []).filter((s) => s.status === "completed").map((s) => (
                <option key={s.id} value={s.id}>{formatDate(s.completed_at, lang)} · {s.profile}</option>
              ))}
            </select>
          </label>
          <label className="field-inline">
            {t("ai.audience")}
            <select value={audience} onChange={(e) => setAudience(e.target.value as Audience)}>
              <option value="particulier">particulier</option>
              <option value="technicien">technicien</option>
            </select>
          </label>
        </div>
        <label className="field">
          {t("ai.question")}
          <textarea rows={2} maxLength={1000} value={question} onChange={(e) => setQuestion(e.target.value)} />
        </label>
        <div className="row">
          <button className="btn" disabled={!sid || provider === "disabled"}
            onClick={async () => sid && setPreview(await api.diagnostics.aiPreview(sid, audience, question || undefined))}>
            {t("ai.preview")}
          </button>
          <button className="btn btn-primary" disabled={!sid || busy || provider === "disabled" || (provider === "cloud" && !consent)} onClick={run}>
            {busy ? t("common.loading") : t("ai.ask")}
          </button>
        </div>
        {provider === "cloud" && (
          <label className="check">
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} /> {t("ai.consent")}
          </label>
        )}
        {preview && (
          <Disclosure label={`${preview.provider} · ${preview.model ?? ""} · ${preview.destination ?? ""}`}>
            <pre className="code">{JSON.stringify(preview.payload, null, 2)}</pre>
          </Disclosure>
        )}
        <ErrorBox error={error} />
        {resp && resp.status !== "ok" && <div className="alert alert-warn">{resp.status} — {resp.error}</div>}
      </Card>

      {shown?.result && (
        <Card title="Interprétation" aside={<span className="small muted">{shown.provider} · {shown.model} · {shown.prompt_version}</span>}>
          <p>{shown.result.summary}</p>
          {shown.result.explanations.map((e) => (
            <div key={e.finding_id} className="subcard">
              <h3>{titles.get(e.finding_id) ?? e.finding_id}</h3>
              <p>{e.explanation}</p>
              {e.facts.length > 0 && <><h4>Faits</h4><ul>{e.facts.map((x) => <li key={x}>{x}</li>)}</ul></>}
              {e.possible_causes.length > 0 && <><h4>Causes possibles</h4><ul>{e.possible_causes.map((x) => <li key={x}>{x}</li>)}</ul></>}
              {e.complementary_tests.length > 0 && <><h4>Vérifications complémentaires</h4><ul>{e.complementary_tests.map((x) => <li key={x}>{x}</li>)}</ul></>}
              <div className="small muted">Preuves citées : {e.evidence_refs.join(", ") || "—"}</div>
            </div>
          ))}
          {shown.result.missing_data.length > 0 && (
            <><h4>Données manquantes</h4><ul>{shown.result.missing_data.map((x) => <li key={x}>{x}</li>)}</ul></>
          )}
          <p className="small muted">Interprétation complémentaire : la gravité, les mesures et le score restent ceux du moteur déterministe.</p>
        </Card>
      )}
    </Page>
  );
}
