import { useEffect, useState } from "react";
import { fetchAudit, fetchCall, fetchCalls } from "../api";

export default function Calls() {
  const [items, setItems] = useState([]);
  const [selected, setSelected] = useState(null);
  const [detail, setDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [riskFilter, setRiskFilter] = useState("");

  useEffect(() => {
    setLoading(true);
    setError("");
    const params = {};
    if (statusFilter) params.status = statusFilter;
    if (riskFilter) params.risk_level = riskFilter;
    fetchCalls(params)
      .then((d) => setItems(d.items || []))
      .catch((e) => setError(e.response?.data?.detail || e.message || "Failed to load calls"))
      .finally(() => setLoading(false));
  }, [statusFilter, riskFilter]);

  async function openCall(id) {
    setSelected(id);
    setDetailLoading(true);
    setError("");
    try {
      const [call, audit] = await Promise.all([fetchCall(id), fetchAudit(id)]);
      setDetail({ call, audit });
    } catch (e) {
      setError(e.response?.data?.detail || e.message || "Failed to load call detail");
    } finally {
      setDetailLoading(false);
    }
  }

  const filtered = items.filter(
    (c) =>
      c.call_id.toLowerCase().includes(q.toLowerCase()) ||
      c.agent_id.toLowerCase().includes(q.toLowerCase())
  );

  let invariants = {};
  if (detail?.audit?.invariant_report) {
    try {
      invariants = JSON.parse(detail.audit.invariant_report);
    } catch {
      invariants = {};
    }
  }

  return (
    <div>
      <h1>Call explorer</h1>
      <p className="sub">Inspect redacted transcripts, detection findings, risk classification, and invariant checks.</p>
      {error && <div className="error">{error}</div>}
      <div className="toolbar">
        <input placeholder="Search call id or agent id" value={q} onChange={(e) => setQ(e.target.value)} />
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="">All processing statuses</option>
          <option value="received">received</option>
          <option value="preprocessing">preprocessing</option>
          <option value="detecting">detecting</option>
          <option value="verifying">verifying</option>
          <option value="completed">completed</option>
          <option value="failed">failed</option>
        </select>
        <select value={riskFilter} onChange={(e) => setRiskFilter(e.target.value)}>
          <option value="">All risk levels</option>
          <option value="safe">safe</option>
          <option value="low">low</option>
          <option value="medium">medium</option>
          <option value="high">high</option>
          <option value="critical">critical</option>
        </select>
      </div>
      <div className="row">
        <div className="card">
          {loading ? (
            <div className="muted">Loading calls…</div>
          ) : filtered.length === 0 ? (
            <div className="empty">No matching calls found.</div>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Call</th>
                    <th>Agent</th>
                    <th>Timestamp</th>
                    <th>Status</th>
                    <th>Risk</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((c) => (
                    <tr
                      key={c.call_id}
                      className={selected === c.call_id ? "selected" : ""}
                      onClick={() => openCall(c.call_id)}
                      style={{ cursor: "pointer" }}
                    >
                      <td className="mono">{c.call_id}</td>
                      <td>{c.agent_id}</td>
                      <td>{new Date(c.timestamp).toLocaleString()}</td>
                      <td><span className={`badge ${c.status}`}>{c.status}</span></td>
                      <td>
                        <span className={`badge ${c.risk_level || ""}`}>{c.risk_level || "—"}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="card">
          {detailLoading ? (
            <div className="muted">Loading call audit…</div>
          ) : !detail ? (
            <div className="empty">Select a call to inspect transcript and verification details.</div>
          ) : (
            <div>
              <div className="status-row">
                <div className="label">{selected} · {detail.call.agent_id}</div>
                <span className={`badge ${detail.audit.risk_level || ""}`}>{detail.audit.risk_level || "pending"}</span>
              </div>

              <div className="detail-grid">
                <div className="card-subtle">
                  <div className="kv-label">Processing status</div>
                  <div className="kv-val">{detail.audit.status}</div>
                </div>
                <div className="card-subtle">
                  <div className="kv-label">Audit outcome</div>
                  <div className="kv-val">{detail.audit.outcome || "N/A"}</div>
                </div>
                <div className="card-subtle">
                  <div className="kv-label">Confidence</div>
                  <div className="kv-val">
                    {detail.audit.confidence !== null && detail.audit.confidence !== undefined
                      ? detail.audit.confidence.toFixed(2)
                      : "N/A"}
                  </div>
                </div>
              </div>

              <div className="label" style={{ marginTop: 12, marginBottom: 6 }}>Conversation transcript (redacted)</div>
              <div className="transcript">
                {detail.call.conversation.map((t) => (
                  <div key={t.sequence} className={`turn ${t.speaker}`}>
                    <strong>{t.speaker}</strong>: {t.text}
                    {t.contains_pii && <span className="badge medium" style={{ marginLeft: 8 }}>PII redacted</span>}
                  </div>
                ))}
              </div>

              <div className="label" style={{ marginTop: 14, marginBottom: 6 }}>Detection results & evidence</div>
              {(detail.audit.findings || []).length === 0 ? (
                <div className="card-subtle muted">No policy violations detected.</div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {detail.audit.findings.map((f) => (
                    <div className="card-subtle" key={f.id}>
                      <div className="status-row">
                        <strong>{f.policy_id} · {f.policy_name}</strong>
                        <span className={`badge ${f.severity}`}>{f.severity}</span>
                      </div>
                      <div className="status-detail">
                        Engine: <span className="mono">{f.source}</span> · Status: <span className="mono">{f.status}</span> · Confidence: <span className="mono">{f.confidence}</span>
                      </div>
                      <div className="status-detail"><strong>Evidence:</strong> {f.evidence || "N/A"}</div>
                      <div className="status-detail"><strong>Reason:</strong> {f.reason}</div>
                    </div>
                  ))}
                </div>
              )}

              <div className="label" style={{ marginTop: 14, marginBottom: 6 }}>Applicable policies</div>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {(detail.audit.applicable_policies || []).map((p) => (
                  <span key={p.id} className="badge false_positive" title={p.name}>
                    {p.id}: {p.name}
                  </span>
                ))}
              </div>

              {Object.keys(invariants).length > 0 && (
                <div style={{ marginTop: 14 }}>
                  <div className="label" style={{ marginBottom: 6 }}>Invariant verification results</div>
                  <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                    {Object.entries(invariants).map(([inv, info]) => (
                      <div key={inv} className="card-subtle status-row" style={{ padding: "8px 10px" }}>
                        <div>
                          <span className="mono" style={{ fontWeight: 600 }}>{inv}</span>{" "}
                          <span className="muted" style={{ fontSize: 12 }}>{info.detail}</span>
                        </div>
                        <span className={`badge ${info.passed ? "safe" : "critical"}`}>
                          {info.passed ? "PASS" : "FAIL"}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
