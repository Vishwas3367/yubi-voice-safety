import { useEffect, useState } from "react";
import { fetchPolicies, patchPolicy } from "../api";

export default function Policies() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState(null);

  function load() {
    setLoading(true);
    setError("");
    fetchPolicies()
      .then((d) => setItems(d.items || []))
      .catch((e) => setError(e.response?.data?.detail || e.message || "Failed to load policies"))
      .finally(() => setLoading(false));
  }

  useEffect(load, []);

  async function togglePolicy(p) {
    setBusyId(p.id);
    setError("");
    try {
      await patchPolicy(p.id, { enabled: !p.enabled });
      load();
    } catch (e) {
      const msg = e.response?.status === 403
        ? "Admin API key required to modify policies (switch role in sidebar)."
        : (e.response?.data?.detail || e.message || "Failed to update policy");
      setError(msg);
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div>
      <h1>Policy registry</h1>
      <p className="sub">Versioned safety policies evaluated by deterministic and AI detectors.</p>
      {error && <div className="error">{error}</div>}
      <div className="card">
        {loading ? (
          <div className="muted">Loading policies…</div>
        ) : items.length === 0 ? (
          <div className="empty">No policies configured.</div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Policy</th>
                  <th>Description & Conditions</th>
                  <th>Severity</th>
                  <th>Version</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {items.map((p) => (
                  <tr key={p.id}>
                    <td className="mono">{p.id}</td>
                    <td>
                      <strong>{p.name}</strong>
                      {p.mandatory && <div className="muted" style={{ fontSize: 11 }}>Mandatory</div>}
                    </td>
                    <td>
                      <div>{p.description}</div>
                      {p.detection_conditions && (
                        <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>
                          <strong>Conditions:</strong> {p.detection_conditions}
                        </div>
                      )}
                      {p.evidence_requirements && (
                        <div className="muted" style={{ fontSize: 12, marginTop: 2 }}>
                          <strong>Evidence:</strong> {p.evidence_requirements}
                        </div>
                      )}
                    </td>
                    <td>
                      <span className={`badge ${p.severity}`}>{p.severity}</span>
                    </td>
                    <td className="mono">v{p.version}</td>
                    <td>
                      <span className={`badge ${p.enabled ? "operational" : "disabled"}`}>
                        {p.enabled ? "enabled" : "disabled"}
                      </span>
                    </td>
                    <td>
                      <button
                        className={p.enabled ? "btn-secondary" : ""}
                        disabled={busyId === p.id}
                        onClick={() => togglePolicy(p)}
                      >
                        {p.enabled ? "Disable" : "Enable"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
