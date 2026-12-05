import { useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import { getApiKey, setApiKey } from "./api";
import Overview from "./pages/Overview";
import Calls from "./pages/Calls";
import Findings from "./pages/Findings";
import Incidents from "./pages/Incidents";
import Policies from "./pages/Policies";
import Analytics from "./pages/Analytics";

export default function App() {
  const [roleKey, setRoleKey] = useState(getApiKey());

  function onRoleChange(e) {
    const val = e.target.value;
    setRoleKey(val);
    setApiKey(val);
    window.location.reload();
  }

  return (
    <div className="app">
      <aside className="sidebar">
        <div>
          <div className="brand">YUBI <span>VOICE SAFETY</span></div>
          <div className="muted" style={{ marginTop: 6, fontSize: 12 }}>
            Post-call audit operations
          </div>
          <nav className="nav">
            <NavLink to="/" end>Overview</NavLink>
            <NavLink to="/calls">Call Explorer</NavLink>
            <NavLink to="/findings">Safety Findings</NavLink>
            <NavLink to="/incidents">Incidents</NavLink>
            <NavLink to="/policies">Policies</NavLink>
            <NavLink to="/analytics">Analytics</NavLink>
          </nav>
        </div>
        <div className="sidebar-footer">
          <label htmlFor="role-select">API Role Key</label>
          <select id="role-select" value={roleKey} onChange={onRoleChange}>
            <option value="dev-reviewer-key">Reviewer (dev-reviewer-key)</option>
            <option value="dev-admin-key">Admin (dev-admin-key)</option>
            <option value="dev-ingest-key">Ingest (dev-ingest-key)</option>
          </select>
        </div>
      </aside>
      <main className="main">
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/calls" element={<Calls />} />
          <Route path="/findings" element={<Findings />} />
          <Route path="/incidents" element={<Incidents />} />
          <Route path="/policies" element={<Policies />} />
          <Route path="/analytics" element={<Analytics />} />
        </Routes>
      </main>
    </div>
  );
}
