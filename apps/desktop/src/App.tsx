import { HashRouter, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import Assistant from "./pages/Assistant";
import Dashboard from "./pages/Dashboard";
import Diagnostics from "./pages/Diagnostics";
import Findings from "./pages/Findings";
import { History, Reports } from "./pages/HistoryReports";
import RepairCenter from "./pages/RepairCenter";
import Settings from "./pages/Settings";
import { Hardware, Performance, Security, Thermal } from "./pages/SystemPages";
import { AppProvider } from "./stores/AppContext";

// HashRouter : fonctionne sans serveur (protocole tauri://).
export default function App() {
  return (
    <AppProvider>
      <HashRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<Dashboard />} />
            <Route path="diagnostics" element={<Diagnostics />} />
            <Route path="findings" element={<Findings />} />
            <Route path="hardware" element={<Hardware />} />
            <Route path="performance" element={<Performance />} />
            <Route path="thermal" element={<Thermal />} />
            <Route path="security" element={<Security />} />
            <Route path="ai" element={<Assistant />} />
            <Route path="history" element={<History />} />
            <Route path="reports" element={<Reports />} />
            <Route path="repair" element={<RepairCenter />} />
            <Route path="settings" element={<Settings />} />
          </Route>
        </Routes>
      </HashRouter>
    </AppProvider>
  );
}
