import { useEffect, useState } from "react";
import { Card, ConfirmDialog, ErrorBox, Loading, Page } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useT } from "../i18n";
import { api } from "../services/api";
import { useApp } from "../stores/AppContext";
import type { AppSettings } from "../types/api";

export default function Settings() {
  const t = useT();
  const { settings, saveSettings, refreshLatest } = useApp();
  const caps = useAsync(() => api.system.capabilities(), []);
  const [form, setForm] = useState<AppSettings | null>(settings);
  const [apiKey, setApiKey] = useState("");
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<Error>();
  const [purge, setPurge] = useState(false);

  useEffect(() => setForm(settings), [settings]);
  if (!form) return <Page title={t("nav.settings")}><Loading /></Page>;

  const set = <K extends keyof AppSettings>(k: K, v: AppSettings[K]) => setForm({ ...form, [k]: v });
  const save = async () => {
    setError(undefined);
    setSaved(false);
    try {
      const { ai, ...rest } = form;
      const { cloud_api_key_set: _ignored, ...aiRest } = ai;
      await saveSettings({ ...rest, ai: aiRest as AppSettings["ai"], ...(apiKey ? { cloud_api_key: apiKey } : {}) });
      setApiKey("");
      setSaved(true);
    } catch (e) {
      setError(e as Error);
    }
  };

  return (
    <Page title={t("nav.settings")} actions={<button className="btn btn-primary" onClick={save}>{t("settings.save")}</button>}>
      {saved && <div className="alert alert-ok" role="status">{t("settings.saved")}</div>}
      <ErrorBox error={error} />
      <div className="grid grid-2">
        <Card title="Interface">
          <label className="field">{t("settings.language")}
            <select value={form.language} onChange={(e) => set("language", e.target.value as AppSettings["language"])}>
              <option value="fr">Français</option><option value="en">English</option>
            </select>
          </label>
          <label className="field">{t("settings.theme")}
            <select value={form.theme} onChange={(e) => set("theme", e.target.value as AppSettings["theme"])}>
              <option value="system">système</option><option value="light">clair</option><option value="dark">sombre</option>
            </select>
          </label>
          <label className="field">{t("settings.audience")}
            <select value={form.audience} onChange={(e) => set("audience", e.target.value as AppSettings["audience"])}>
              <option value="particulier">particulier</option><option value="technicien">technicien</option>
            </select>
          </label>
        </Card>

        <Card title={t("settings.ai")}>
          <label className="field">Fournisseur
            <select value={form.ai.provider} onChange={(e) => set("ai", { ...form.ai, provider: e.target.value as AppSettings["ai"]["provider"] })}>
              <option value="disabled">désactivé</option>
              <option value="local">local (Ollama)</option>
              <option value="cloud">cloud (API compatible OpenAI)</option>
            </select>
          </label>
          {form.ai.provider === "local" && (
            <>
              <label className="field">URL locale<input value={form.ai.local_url} onChange={(e) => set("ai", { ...form.ai, local_url: e.target.value })} /></label>
              <label className="field">Modèle<input value={form.ai.local_model} onChange={(e) => set("ai", { ...form.ai, local_model: e.target.value })} /></label>
            </>
          )}
          {form.ai.provider === "cloud" && (
            <>
              <label className="field">URL de l'API (HTTPS)<input value={form.ai.cloud_base_url} onChange={(e) => set("ai", { ...form.ai, cloud_base_url: e.target.value })} /></label>
              <label className="field">Modèle<input value={form.ai.cloud_model} onChange={(e) => set("ai", { ...form.ai, cloud_model: e.target.value })} /></label>
              <label className="field">Clé API {form.ai.cloud_api_key_set ? "(enregistrée — laisser vide pour conserver)" : ""}
                <input type="password" autoComplete="off" value={apiKey} onChange={(e) => setApiKey(e.target.value)} />
              </label>
              <label className="check">
                <input type="checkbox" checked={form.ai.cloud_consent} onChange={(e) => set("ai", { ...form.ai, cloud_consent: e.target.checked })} />
                J'autorise l'envoi de constats expurgés vers ce fournisseur (un consentement est redemandé à chaque analyse).
              </label>
            </>
          )}
        </Card>

        <Card title={t("settings.privacy")}>
          <label className="check"><input type="checkbox" checked={form.privacy.redact_logs} onChange={(e) => set("privacy", { ...form.privacy, redact_logs: e.target.checked })} /> Expurger les journaux (recommandé)</label>
          <p className="small muted">Noms d'utilisateur, chemins personnels, adresses IP/MAC, e-mails, numéros de série et secrets sont masqués avant affichage, stockage ou envoi IA.</p>
        </Card>

        <Card title={t("settings.retention")}>
          <label className="field">Métriques détaillées (jours)<input type="number" min={1} max={3650} value={form.retention.metrics_days} onChange={(e) => set("retention", { ...form.retention, metrics_days: Number(e.target.value) })} /></label>
          <label className="field">Sessions (jours)<input type="number" min={1} max={3650} value={form.retention.sessions_days} onChange={(e) => set("retention", { ...form.retention, sessions_days: Number(e.target.value) })} /></label>
          <button className="btn btn-danger" onClick={() => setPurge(true)}>{t("settings.purge")}</button>
        </Card>

        <Card title={t("settings.diagnostics")}>
          <label className="field">Profil par défaut
            <select value={form.diagnostics.default_profile} onChange={(e) => set("diagnostics", { ...form.diagnostics, default_profile: e.target.value as AppSettings["diagnostics"]["default_profile"] })}>
              <option value="quick">rapide</option><option value="standard">standard</option><option value="deep">approfondi</option>
            </select>
          </label>
          <label className="field">Fenêtre d'analyse des journaux (heures)<input type="number" min={1} max={720} value={form.diagnostics.log_window_hours} onChange={(e) => set("diagnostics", { ...form.diagnostics, log_window_hours: Number(e.target.value) })} /></label>
          <label className="field">Cibles de test réseau (séparées par des virgules)
            <input value={form.diagnostics.network_targets.join(", ")} onChange={(e) => set("diagnostics", { ...form.diagnostics, network_targets: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })} />
          </label>
        </Card>

        <Card title={t("settings.capabilities")}>
          {caps.data && (
            <ul className="caps">
              {caps.data.tools.map((x) => (
                <li key={x.command} className={x.available ? "ok" : "missing"}>
                  <span aria-hidden="true">{x.available ? "✓" : "✗"}</span> <code>{x.command}</code> — {x.purpose}
                  {!x.available && <span className="small muted"> (paquet {x.package})</span>}
                </li>
              ))}
            </ul>
          )}
          {caps.data && caps.data.missing_packages.length > 0 && (
            <pre className="code">sudo apt install {caps.data.missing_packages.join(" ")}</pre>
          )}
        </Card>
      </div>
      <ConfirmDialog open={purge} title={t("settings.purge")} onCancel={() => setPurge(false)}
        onConfirm={async () => { await api.history.purge(); setPurge(false); refreshLatest(); }}>
        <p>{t("settings.purgeConfirm")}</p>
      </ConfirmDialog>
    </Page>
  );
}
