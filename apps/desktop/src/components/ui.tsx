import { useState, type ReactNode } from "react";
import { useT } from "../i18n";
import { formatDate, formatValue, STATUS_LABEL } from "../services/format";
import { useApp } from "../stores/AppContext";
import type { Confidence, HealthScore, Measurement, Severity } from "../types/api";

export function Page({ title, actions, children }: { title: string; actions?: ReactNode; children: ReactNode }) {
  return (
    <main className="page" aria-labelledby="page-title">
      <header className="page-header">
        <h1 id="page-title">{title}</h1>
        {actions && <div className="page-actions">{actions}</div>}
      </header>
      {children}
    </main>
  );
}

export function Card({ title, children, className = "", aside }: { title?: ReactNode; children: ReactNode; className?: string; aside?: ReactNode }) {
  return (
    <section className={`card ${className}`}>
      {(title || aside) && (
        <div className="card-head">
          {title && <h2>{title}</h2>}
          {aside}
        </div>
      )}
      {children}
    </section>
  );
}

export function SeverityBadge({ severity }: { severity: Severity }) {
  const t = useT();
  return <span className={`badge sev-${severity}`}>{t(`sev.${severity}`)}</span>;
}

export function ConfidenceBadge({ confidence }: { confidence: Confidence }) {
  const t = useT();
  return <span className={`badge conf conf-${confidence}`}>{t(`conf.${confidence}`)}</span>;
}

export function Loading() {
  const t = useT();
  return <p className="muted" role="status">{t("common.loading")}</p>;
}

export function ErrorBox({ error }: { error: Error | undefined }) {
  if (!error) return null;
  return <div className="alert alert-error" role="alert">{error.message}</div>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}

export function ProgressBar({ value, label }: { value: number; label?: string }) {
  return (
    <div className="progress" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={value} aria-label={label}>
      <div className="progress-fill" style={{ width: `${Math.min(100, Math.max(0, value))}%` }} />
    </div>
  );
}

/** Jauge du score : toujours accompagnée de son explication et de la couverture (CDC §11.3). */
export function ScoreGauge({ score }: { score: HealthScore | null | undefined }) {
  const t = useT();
  const v = score?.value ?? null;
  const r = 52;
  const c = 2 * Math.PI * r;
  const frac = v === null ? 0 : v / 100;
  const tone = v === null ? "na" : v >= 85 ? "good" : v >= 60 ? "warn" : "bad";
  return (
    <div className="score">
      <svg viewBox="0 0 128 128" className={`score-ring tone-${tone}`} aria-hidden="true">
        <circle cx="64" cy="64" r={r} className="ring-bg" />
        <circle cx="64" cy="64" r={r} className="ring-fg" strokeDasharray={`${c * frac} ${c}`} transform="rotate(-90 64 64)" />
      </svg>
      <div className="score-text">
        <div className="score-value" aria-label={t("score.title")}>{v === null ? "—" : Math.round(v)}</div>
        <div className="score-sub">{v === null ? t("score.na") : "/ 100"}</div>
      </div>
      <div className="score-meta">
        <strong>{t("score.title")}</strong>
        <p className="small">{t("score.explain")}</p>
        {score && (
          <p className="small">
            {t("dash.coverage")} : {Math.round(score.coverage * 100)} %
            {score.not_evaluated.length > 0 && <> · {t("dash.notEvaluated")} : {score.not_evaluated.join(", ")}</>}
            {" · "}{score.formula_version}
          </p>
        )}
      </div>
    </div>
  );
}

export function MetricTile({ label, m, fallback }: { label: string; m?: Measurement; fallback?: string }) {
  const { lang } = useApp();
  const st = m?.status ?? "unavailable";
  return (
    <div className={`tile ${st !== "ok" ? "tile-na" : ""}`} title={m ? `${m.source} · ${formatDate(m.collected_at, lang)}` : undefined}>
      <div className="tile-label">{label}</div>
      <div className="tile-value">{m && st === "ok" ? formatValue(m.value, m.unit, lang) : fallback ?? STATUS_LABEL[st][lang]}</div>
      {m?.quality && <div className="tile-note">{m.quality}</div>}
    </div>
  );
}

export function MeasurementTable({ ms }: { ms: Measurement[] }) {
  const t = useT();
  const { lang } = useApp();
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr><th>Mesure</th><th>Composant</th><th>Valeur</th><th>{t("common.source")}</th><th>État</th><th>{t("common.collected")}</th></tr>
        </thead>
        <tbody>
          {ms.map((m, i) => (
            <tr key={`${m.metric}-${m.component}-${i}`} className={m.status !== "ok" ? "row-na" : ""}>
              <td><code>{m.metric}</code></td>
              <td>{m.component}</td>
              <td>{formatValue(m.value, m.unit, lang)}</td>
              <td className="small">{m.source}</td>
              <td className="small" title={m.quality ?? undefined}>{STATUS_LABEL[m.status][lang]}{m.quality ? " ⓘ" : ""}</td>
              <td className="small">{formatDate(m.collected_at, lang)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Disclosure({ label, children }: { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="disclosure">
      <button type="button" className="link" aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? "▾" : "▸"} {label}
      </button>
      {open && <div className="disclosure-body">{children}</div>}
    </div>
  );
}

export function ConfirmDialog({ open, title, children, onConfirm, onCancel, confirmLabel }: {
  open: boolean; title: string; children: ReactNode; onConfirm: () => void; onCancel: () => void; confirmLabel?: string;
}) {
  const t = useT();
  if (!open) return null;
  return (
    <div className="modal-backdrop" role="presentation" onKeyDown={(e) => e.key === "Escape" && onCancel()}>
      <div className="modal" role="dialog" aria-modal="true" aria-labelledby="dlg-title">
        <h2 id="dlg-title">{title}</h2>
        <div>{children}</div>
        <div className="modal-actions">
          <button type="button" className="btn" onClick={onCancel} autoFocus>{t("common.cancel")}</button>
          <button type="button" className="btn btn-danger" onClick={onConfirm}>{confirmLabel ?? t("common.confirm")}</button>
        </div>
      </div>
    </div>
  );
}
