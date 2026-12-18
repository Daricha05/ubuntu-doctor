import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { FindingCard } from "../components/FindingCard";
import { Card, Empty, ErrorBox, Loading, Page } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useT } from "../i18n";
import { api } from "../services/api";
import { formatDate } from "../services/format";
import { useApp } from "../stores/AppContext";
import type { FindingStatus } from "../types/api";

export default function Findings() {
  const t = useT();
  const { latest, lang } = useApp();
  const [params, setParams] = useSearchParams();
  const sessions = useAsync(() => api.history.list(30), []);
  const id = params.get("id") ?? latest?.id ?? null;
  const [filters, setFilters] = useState({ severity: "", confidence: "", module: "", status: "" });
  const findings = useAsync(() => api.diagnostics.findings(id!, filters), [id, JSON.stringify(filters)], !!id);

  const setStatus = async (uid: string | null, status: FindingStatus) => {
    if (!uid) return;
    await api.diagnostics.setFindingStatus(uid, status);
    findings.reload();
  };

  const LABELS: Record<keyof typeof filters, string> = { severity: "gravité", confidence: "confiance", module: "module", status: "état" };
  const sel = (key: keyof typeof filters, options: string[]) => (
    <label className="field-inline">
      {LABELS[key]}
      <select value={filters[key]} onChange={(e) => setFilters({ ...filters, [key]: e.target.value })}>
        <option value="">{t("findings.all")}</option>
        {options.map((o) => <option key={o} value={o}>{o}</option>)}
      </select>
    </label>
  );

  return (
    <Page title={t("nav.findings")}>
      <Card title={t("findings.filters")}>
        <div className="filters">
          <label className="field-inline">
            session
            <select value={id ?? ""} onChange={(e) => setParams({ id: e.target.value })}>
              {(sessions.data ?? []).filter((s) => s.status === "completed").map((s) => (
                <option key={s.id} value={s.id}>{formatDate(s.completed_at, lang)} · {s.profile}</option>
              ))}
            </select>
          </label>
          {sel("severity", ["critical", "high", "medium", "low", "info"])}
          {sel("confidence", ["confirmed", "high", "medium", "low", "not_testable"])}
          {sel("module", ["storage", "cpu", "memory", "thermal", "gpu", "power", "system", "network", "security", "performance"])}
          {sel("status", ["open", "acknowledged", "resolved", "ignored"])}
        </div>
      </Card>
      {!id && <Empty>{t("dash.never")}</Empty>}
      {findings.loading && <Loading />}
      <ErrorBox error={findings.error} />
      {findings.data && findings.data.length === 0 && <Empty>{t("findings.empty")}</Empty>}
      <div className="stack">
        {findings.data?.map((f) => (
          <div key={f.uid ?? f.id}>
            <FindingCard finding={f} />
            <div className="finding-status">
              <label className="field-inline small">
                état
                <select value={f.status} onChange={(e) => setStatus(f.uid, e.target.value as FindingStatus)}>
                  {["open", "acknowledged", "resolved", "ignored"].map((s) => <option key={s}>{s}</option>)}
                </select>
              </label>
            </div>
          </div>
        ))}
      </div>
    </Page>
  );
}
