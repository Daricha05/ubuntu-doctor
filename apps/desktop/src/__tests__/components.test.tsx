import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import type { Finding, HealthScore } from "../types/api";

vi.mock("../services/api", () => ({
  api: {
    health: vi.fn().mockResolvedValue({ status: "ok", version: "test" }),
    settings: { get: vi.fn().mockResolvedValue(null) },
    diagnostics: { latest: vi.fn().mockResolvedValue(null) },
  },
  subscribeProgress: vi.fn(),
}));

import { FindingCard } from "../components/FindingCard";
import { ScoreGauge } from "../components/ui";
import { AppProvider } from "../stores/AppContext";

const wrap = (ui: React.ReactNode) => render(<AppProvider><MemoryRouter>{ui}</MemoryRouter></AppProvider>);

const finding: Finding = {
  id: "finding.storage.smart_media_errors.nvme0n1", uid: "fnd_1", rule_id: "storage.smart_media_errors", rule_version: "1",
  module: "storage", component: "disk:nvme0n1", title: "Erreurs média signalées par le disque", description: "17 erreurs",
  severity: "high", confidence: "confirmed", status: "open",
  evidence: [{ id: "ev_1", metric: "nvme_media_errors", observed_value: 17, unit: "count", source: "smartctl -j",
    collected_at: "2026-12-17T12:00:00Z", note: null }],
  probable_causes: ["Usure du support"],
  recommendations: [{ id: "r1", priority: 1, action_type: "backup_data", title: "Sauvegarder", description: null,
    requires_user_approval: false, repair_action_id: null, repair_params: {} },
    { id: "r2", priority: 2, action_type: "cleanup", title: "Nettoyer", description: null,
    requires_user_approval: true, repair_action_id: "apt_clean", repair_params: {} }],
  limitations: ["Compteurs cumulatifs"], requires_physical_test: false, correlated_with: [],
};

describe("FindingCard", () => {
  it("sépare gravité et confiance et affiche preuve, source et limites", async () => {
    wrap(<FindingCard finding={finding} />);
    expect(screen.getByText("Élevée")).toBeInTheDocument();
    expect(screen.getByText("Confirmé")).toBeInTheDocument();
    expect(screen.getByText("nvme_media_errors")).toBeInTheDocument();
    expect(screen.getByText(/smartctl -j/)).toBeInTheDocument();
    expect(screen.getByText("Compteurs cumulatifs")).toBeInTheDocument();
    // une action de réparation n'est jamais un bouton d'exécution directe : elle ouvre une prévisualisation
    expect(screen.getByRole("button", { name: "Préparer l'action" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /exécuter/i })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /Vue technique/ }));
    expect(screen.getByText("storage.smart_media_errors")).toBeInTheDocument();
  });
});

describe("ScoreGauge", () => {
  it("explique le score et affiche la couverture", () => {
    const s: HealthScore = { value: 72.5, formula_version: "score-v1", coverage: 0.85, not_evaluated: ["gpu"], domains: [],
      disclaimer: "" };
    wrap(<ScoreGauge score={s} />);
    expect(screen.getByText("73")).toBeInTheDocument();
    expect(screen.getByText(/pas une probabilité de panne/)).toBeInTheDocument();
    expect(screen.getByText(/85 %/)).toBeInTheDocument();
    expect(screen.getByText(/gpu/)).toBeInTheDocument();
  });
  it("n'invente pas de score quand il n'est pas calculable", () => {
    wrap(<ScoreGauge score={{ value: null, formula_version: "score-v1", coverage: 0, not_evaluated: [], domains: [], disclaimer: "" }} />);
    expect(screen.getByText("non calculable")).toBeInTheDocument();
  });
});
