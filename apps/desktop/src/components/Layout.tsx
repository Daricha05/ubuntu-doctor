import { NavLink, Outlet } from "react-router-dom";
import { useT, type TKey } from "../i18n";
import { useApp } from "../stores/AppContext";
import { LiveProvider, useLive } from "../stores/LiveContext";
import { Icon } from "./icons";

const NAV: { to: string; key: TKey; icon: string; group?: string }[] = [
  { to: "/", key: "nav.dashboard", icon: "pulse", group: "Surveillance" },
  { to: "/performance", key: "nav.performance", icon: "gauge" },
  { to: "/thermal", key: "nav.thermal", icon: "thermo" },
  { to: "/hardware", key: "nav.hardware", icon: "chip" },
  { to: "/diagnostics", key: "nav.diagnostics", icon: "play", group: "Diagnostic" },
  { to: "/findings", key: "nav.findings", icon: "alert" },
  { to: "/security", key: "nav.security", icon: "shield" },
  { to: "/ai", key: "nav.ai", icon: "spark" },
  { to: "/history", key: "nav.history", icon: "history", group: "Suivi" },
  { to: "/reports", key: "nav.reports", icon: "file" },
  { to: "/repair", key: "nav.repair", icon: "wrench" },
  { to: "/settings", key: "nav.settings", icon: "gear" },
];

function Heartbeat() {
  const { online } = useApp();
  const { latest, error } = useLive();
  const state = online === false || error ? "off" : latest ? "on" : "wait";
  const up = latest ? `${Math.floor(latest.uptime_s / 3600)} h ${Math.floor((latest.uptime_s % 3600) / 60)} min` : "";
  return (
    <div className={`heartbeat hb-${state}`} role="status">
      <svg viewBox="0 0 120 24" aria-hidden="true"><path d="M0 12h38l6-9 8 18 6-12 4 3h58" /></svg>
      <div>
        <strong>{state === "off" ? "Moteur injoignable" : state === "on" ? "Surveillance active" : "Connexion…"}</strong>
        {up && <span>allumé depuis {up}</span>}
      </div>
    </div>
  );
}

export function Layout() {
  const t = useT();
  const { online, activeDiagnostic } = useApp();
  return (
    <LiveProvider enabled={!!online}>
      <div className="shell">
        <a className="skip" href="#page-title">Aller au contenu</a>
        <nav className="sidebar" aria-label="Navigation principale">
          <div className="brand">
            <span className="brand-mark" aria-hidden="true"><Icon name="cross" size={20} /></span>
            <div>
              <div className="brand-name">Ubuntu Doctor</div>
              <div className="brand-sub">santé de la machine</div>
            </div>
          </div>
          <ul>
            {NAV.map((n) => (
              <li key={n.to}>
                {n.group && <div className="nav-group">{n.group}</div>}
                <NavLink to={n.to} end={n.to === "/"} className={({ isActive }) => (isActive ? "active" : "")}>
                  <Icon name={n.icon} />
                  <span>{t(n.key)}</span>
                  {n.to === "/diagnostics" && activeDiagnostic && <span className="dot" aria-label="analyse en cours" />}
                </NavLink>
              </li>
            ))}
          </ul>
          {online !== null && <Heartbeat />}
        </nav>
        <div className="content">
          <Outlet />
        </div>
      </div>
    </LiveProvider>
  );
}
