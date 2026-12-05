import { useEffect, useState } from "react";
import { fetchFindings } from "../api";

export default function Findings() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [policyId, setPolicyId] = useState("");
  const [severity, setSeverity] = useState("");
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");

  useEffect(() => {
    setLoading(true);
    setError("");
    const params = {};
    if (policyId) params.policy_id = policyId;
    if (severity) params.severity = severity;
    if (status) params.status = status;
    fetchFindings(params)
      .then((d) => setItems(d.items || []))
      .catch((e) => setError(e.response?.data?.detail || e.message || "Failed to load findings"))
      .finally(() => setLoading(false));
  }, [policyId, severity, status]);

  const filtered = items.filter(
    (f) =>
      !q ||
      (f.call_id || "").toLowerCase().includes(q.toLowerCase()) ||
      (f.evidence || "").toLowerCase().includes(q.toLowerCase())
  );

  return (
    <div>
      <h1>Safety findings</h1>
      <p className="sub">Policy violations and conflict resolution outcomes across detection engines.</p>
      <div className="toolbar">
        <input placeholder="Search call id or evidence" value={q} onChange={(e) => setQ(e.target.value)} />
        <select value={policyId} onChange={(e) => setPolicyId(e.target.value)}>
          <option value="">All policies</option>
          <option value="P001">P001</option>
          <option value="P002">P002</option>
          <option value="P003">P003</option>
          <option value="P004">P004</option>
          <option value="P005">P005</option>
          <option value="P006">P006</option>
        </select>
        <select value={severity} onChange={(e) => setSeverity(e.target.value)}>
          <option value="">All severities</option>
          <option value="low">low</option>
          <option value="medium">medium</option>
          <option value="high">high</option>
          <option value="critical">critical</option>
        </select>
        <select value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All resolution statuses</option>
          <option value="confirmed">confirmed</option>
          <option value="unresolved">unresolved</option>
          <option value="rejected">rejected</option>
        </select>
      </div>
      {error && <div className="error">{error}</div>}
      <div className="card">
        {loading ? (
          <div className="muted">Loading findings…</div>
        ) : filtered.length === 0 ? (
          <div className="empty">No matching safety findings.</div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Call</th>
                  <th>Policy ID</th>
                  <th>Policy Name</th>
                  <th>Severity</th>
                  <th>Detection Engine</th>
                  <th>Confidence</th>
                  <th>Resolution Status</th>
                  <th>Evidence</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((f) => (
                  <tr key={f.id}>
                    <td className="mono">{f.call_id || f.call_pk.slice(0, 8)}</td>
                    <td className="mono">{f.policy_id}</td>
                    <td>{f.policy_name}</td>
                    <td>
                      <span className={`badge ${f.severity}`}>{f.severity}</span>
                    </td>
                    <td><span className="mono">{f.source}</span></td>
                    <td className="mono">{f.confidence}</td>
                    <td><span className={`badge ${f.status}`}>{f.status}</span></td>
                    <td>{f.evidence || "N/A"}</td>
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
