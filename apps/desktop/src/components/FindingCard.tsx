import { useNavigate } from "react-router-dom";
import { useT } from "../i18n";
import { formatDate, formatValue } from "../services/format";
import { useApp } from "../stores/AppContext";
import type { Finding } from "../types/api";
import { ConfidenceBadge, Disclosure, SeverityBadge } from "./ui";

/** Un constat : gravité ET confiance séparées, preuves datées et sourcées, limites (critères 26 et 28). */
export function FindingCard({ finding, compact = false }: { finding: Finding; compact?: boolean }) {
  const t = useT();
  const { lang } = useApp();
  const nav = useNavigate();
  const f = finding;
  return (
    <article className={`finding sev-border-${f.severity}`} aria-label={f.title}>
      <header className="finding-head">
        <h3>{f.title}</h3>
        <div className="badges">
          <SeverityBadge severity={f.severity} />
          <ConfidenceBadge confidence={f.confidence} />
          <span className="badge mod">{f.module}</span>
        </div>
      </header>
      {f.description && <p>{f.description}</p>}
      {!compact && (
        <>
          {f.evidence.length > 0 && (
            <div className="finding-section">
              <h4>{t("finding.evidence")}</h4>
              <ul className="evidence">
                {f.evidence.map((e, i) => (
                  <li key={e.id ?? i}>
                    <code>{e.metric}</code> = <strong>{formatValue(e.observed_value, e.unit, lang)}</strong>
                    <span className="small muted"> · {e.source} · {formatDate(e.collected_at, lang)}</span>
                    {e.note && <div className="small muted">{e.note}</div>}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {f.probable_causes.length > 0 && (
            <div className="finding-section">
              <h4>{t("finding.causes")}</h4>
              <ul>{f.probable_causes.map((c) => <li key={c}>{c}</li>)}</ul>
            </div>
          )}
          {f.recommendations.length > 0 && (
            <div className="finding-section">
              <h4>{t("finding.recommendations")}</h4>
              <ol className="recs">
                {[...f.recommendations].sort((a, b) => a.priority - b.priority).map((r, i) => (
                  <li key={r.id ?? i}>
                    <span className="badge prio">P{r.priority}</span> {r.title}
                    {r.description && <div className="small muted">{r.description}</div>}
                    {r.repair_action_id && (
                      <button type="button" className="btn btn-sm"
                        onClick={() => nav("/repair", { state: { action: r.repair_action_id, params: r.repair_params, finding: f.uid } })}>
                        {t("finding.prepareRepair")}
                      </button>
                    )}
                  </li>
                ))}
              </ol>
            </div>
          )}
          {f.limitations.length > 0 && (
            <div className="finding-section limits">
              <h4>{t("finding.limitations")}</h4>
              <ul>{f.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
            </div>
          )}
          {f.requires_physical_test && <p className="small note">{t("finding.physical")}</p>}
          <Disclosure label={t("common.technical")}>
            <dl className="kv small">
              <dt>id</dt><dd><code>{f.id}</code></dd>
              <dt>règle</dt><dd><code>{f.rule_id}</code> v{f.rule_version}</dd>
              {f.component && (<><dt>composant</dt><dd>{f.component}</dd></>)}
              {f.correlated_with.length > 0 && (<><dt>{t("finding.correlated")}</dt><dd>{f.correlated_with.join(", ")}</dd></>)}
            </dl>
          </Disclosure>
        </>
      )}
    </article>
  );
}
