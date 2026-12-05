import { useEffect, useState } from "react";
import { fetchIncident, fetchIncidents, patchIncident } from "../api";

export default function Incidents() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [q, setQ] = useState("");
  const [selectedDetail, setSelectedDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [reviewerName, setReviewerName] = useState("safety-reviewer");
  const [reviewNotes, setReviewNotes] = useState("");
  const [saving, setSaving] = useState(false);

  function load() {
    setLoading(true);
    setError("");
    fetchIncidents(statusFilter ? { status: statusFilter } : {})
      .then((d) => setItems(d.items || []))
      .catch((e) => setError(e.response?.data?.detail || e.message || "Failed to load incidents"))
      .finally(() => setLoading(false));
  }

  useEffect(load, [statusFilter]);

  async function inspect(id) {
    setDetailLoading(true);
    setError("");
    try {
      const detail = await fetchIncident(id);
      setSelectedDetail(detail);
      if (detail.assigned_reviewer) setReviewerName(detail.assigned_reviewer);
    } catch (e) {
      setError(e.response?.data?.detail || e.message || "Failed to load incident details");
    } finally {
      setDetailLoading(false);
    }
  }

  async function update(id, status) {
    setSaving(true);
    setError("");
    try {
      await patchIncident(id, {
        status,
        notes: reviewNotes.trim() || `Status updated to ${status}`,
        assigned_reviewer: reviewerName.trim() || "reviewer",
      });
      setReviewNotes("");
      load();
      if (selectedDetail?.id === id) {
        setSelectedDetail(await fetchIncident(id));
      }
    } catch (e) {
      setError(e.response?.data?.detail || e.message || "Failed to update incident");
    } finally {
      setSaving(false);
    }
  }

  const filtered = items.filter(
    (i) =>
      !q ||
      (i.call_id || "").toLowerCase().includes(q.toLowerCase()) ||
      i.policy_id.toLowerCase().includes(q.toLowerCase()) ||
      i.id.toLowerCase().includes(q.toLowerCase())
  );

  return (
    <div>
      <h1>Incident management</h1>
      <p className="sub">Triage, escalate, resolve, or mark false positives. All review decisions are append-only.</p>
      <div className="toolbar">
        <input placeholder="Search incident, call, or policy" value={q} onChange={(e) => setQ(e.target.value)} />
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="">All review statuses</option>
          <option value="open">open</option>
          <option value="under_review">under_review</option>
          <option value="escalated">escalated</option>
          <option value="resolved">resolved</option>
          <option value="false_positive">false_positive</option>
        </select>
      </div>
      {error && <div className="error">{error}</div>}

      <div className="row">
        <div className="card">
          {loading ? (
            <div className="muted">Loading incidents…</div>
          ) : filtered.length === 0 ? (
            <div className="empty">No matching incidents.</div>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Incident ID</th>
                    <th>Related Call</th>
                    <th>Policy Violation</th>
                    <th>Severity</th>
                    <th>Review Status</th>
                    <th>Human Reviewer</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((i) => (
                    <tr
                      key={i.id}
                      className={selectedDetail?.id === i.id ? "selected" : ""}
                      onClick={() => inspect(i.id)}
                      style={{ cursor: "pointer" }}
                    >
                      <td className="mono">{i.id.slice(0, 8)}</td>
                      <td className="mono">{i.call_id}</td>
                      <td>{i.policy_id} · {i.policy_name}</td>
                      <td>
                        <span className={`badge ${i.severity}`}>{i.severity}</span>
                      </td>
                      <td><span className={`badge ${i.status}`}>{i.status}</span></td>
                      <td>{i.assigned_reviewer || "unassigned"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="card">
          {detailLoading ? (
            <div className="muted">Loading incident details…</div>
          ) : !selectedDetail ? (
            <div className="empty">Select an incident to view details, update status, and inspect history.</div>
          ) : (
            <div>
              <div className="status-row">
                <div className="label">Incident {selectedDetail.id.slice(0, 8)}</div>
                <span className={`badge ${selectedDetail.severity}`}>{selectedDetail.severity}</span>
              </div>

              <div className="detail-grid">
                <div className="card-subtle">
                  <div className="kv-label">Related call</div>
                  <div className="kv-val">{selectedDetail.call_id}</div>
                </div>
                <div className="card-subtle">
                  <div className="kv-label">Policy</div>
                  <div className="kv-val">{selectedDetail.policy_id}</div>
                </div>
                <div className="card-subtle">
                  <div className="kv-label">Current status</div>
                  <div className="kv-val">{selectedDetail.status}</div>
                </div>
                <div className="card-subtle">
                  <div className="kv-label">Reviewer</div>
                  <div className="kv-val">{selectedDetail.assigned_reviewer || "unassigned"}</div>
                </div>
              </div>

              <div className="card-subtle" style={{ marginBottom: 12 }}>
                <div className="kv-label">Summary</div>
                <div style={{ fontSize: 13, marginTop: 4 }}>{selectedDetail.summary || "No summary recorded."}</div>
                <div className="muted" style={{ fontSize: 11, marginTop: 6 }}>
                  Policy: {selectedDetail.policy_name} · Created {new Date(selectedDetail.created_at).toLocaleString()}
                </div>
              </div>

              <div className="label" style={{ marginBottom: 6 }}>Update review status</div>
              <div style={{ display: "flex", flexDirection: "column", gap: 8, marginBottom: 14 }}>
                <input
                  placeholder="Reviewer name"
                  value={reviewerName}
                  onChange={(e) => setReviewerName(e.target.value)}
                />
                <textarea
                  rows={2}
                  placeholder="Review notes (optional)"
                  value={reviewNotes}
                  onChange={(e) => setReviewNotes(e.target.value)}
                />
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  <button disabled={saving} onClick={() => update(selectedDetail.id, "under_review")}>Under Review</button>
                  <button disabled={saving} className="btn-danger" onClick={() => update(selectedDetail.id, "escalated")}>Escalate</button>
                  <button disabled={saving} onClick={() => update(selectedDetail.id, "resolved")}>Resolve</button>
                  <button disabled={saving} className="btn-secondary" onClick={() => update(selectedDetail.id, "false_positive")}>False Positive</button>
                </div>
              </div>

              <div className="label" style={{ marginBottom: 6 }}>Incident history</div>
              {(selectedDetail.reviews || []).length === 0 ? (
                <div className="card-subtle muted">No review decisions logged yet.</div>
              ) : (
                <div className="table-wrap">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Reviewer</th>
                        <th>Transition</th>
                        <th>Notes</th>
                        <th>Time</th>
                      </tr>
                    </thead>
                    <tbody>
                      {selectedDetail.reviews.map((r) => (
                        <tr key={r.id}>
                          <td>{r.reviewer}</td>
                          <td className="mono">{r.from_status} → {r.to_status}</td>
                          <td>{r.notes}</td>
                          <td>{new Date(r.created_at).toLocaleString()}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
