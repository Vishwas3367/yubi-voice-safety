import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { fetchHealth, fetchOverview, fetchSystemStatus } from "../api";

const COLORS = ["#3dd6c6", "#7aa2ff", "#f5c261", "#ff6b7a", "#3ecf8e"];
const TOOLTIP_STYLE = { backgroundColor: "#121a2b", border: "1px solid #243049", borderRadius: 8, color: "#e7eefc" };

const ENGINE_LABELS = [
  ["rule_engine", "Deterministic Rule Engine"],
  ["ai_detector", "AI Contextual Detection"],
  ["invariant_verifier", "Invariant Verification"],
  ["conflict_resolver", "Conflict Resolution"],
  ["redis", "Redis Cache & Broker"],
  ["celery_worker", "Celery Worker"],
  ["postgresql", "PostgreSQL Database"],
];

function fmtMetric(val, suffix = "") {
  if (val === null || val === undefined) return "N/A";
  return `${val}${suffix}`;
}

export default function Overview() {
  const [data, setData] = useState(null);
  const [health, setHealth] = useState(null);
  const [sys, setSys] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([fetchOverview(), fetchHealth(), fetchSystemStatus()])
      .then(([d, h, s]) => {
        setData(d);
        setHealth(h);
        setSys(s);
      })
      .catch((e) => setError(e.response?.data?.detail || e.message || "Failed to load overview"));
  }, []);

  if (error) return <div className="error">Could not load overview. Ensure the API is running on :8000. ({error})</div>;
  if (!data) return <div className="muted">Loading overview…</div>;

  const cards = [
    ["Total calls audited", data.total_calls],
    ["Safe interactions", data.safe_interactions],
    ["Violations detected", data.violations_detected],
    ["Critical incidents", data.critical_incidents],
    ["Pending reviews", data.pending_reviews],
    ["Violation rate", `${((data.violation_detection_rate || 0) * 100).toFixed(1)}%`],
  ];

  const perf = sys?.performance || {};
  const perfCards = [
    ["Total calls processed", fmtMetric(perf.total_calls_processed)],
    ["Avg processing latency", fmtMetric(perf.avg_latency_ms, " ms")],
    ["P95 latency", fmtMetric(perf.p95_latency_ms, " ms")],
    ["P99 latency", fmtMetric(perf.p99_latency_ms, " ms")],
    ["Processing throughput", fmtMetric(perf.throughput_cps, " calls/s")],
    ["Queue depth", fmtMetric(perf.queue_depth)],
    ["Failed audits", fmtMetric(perf.failed_audits)],
  ];

  const timeline = data.violations_over_time || [];
  const severity = Object.entries(data.severity_distribution || {}).map(([name, value]) => ({ name, value }));
  const policy = Object.entries(data.policy_distribution || {}).map(([name, value]) => ({ name, value }));
  const agents = data.agent_performance || [];
  const criticalIncidents = data.recent_critical_incidents || [];
  const engines = sys?.engines || {};

  return (
    <div>
      <h1>Safety operations overview</h1>
      <p className="sub">
        Live post-call auditing metrics. Pre-response speech blocking is not active in this version.
        {health ? ` · API ${health.status} · Mode ${perf.audit_mode || (health.audit_sync ? "sync" : "async")}` : ""}
      </p>

      <div className="grid">
        {cards.map(([label, value]) => (
          <div className="card" key={label}>
            <div className="label">{label}</div>
            <div className="value">{value ?? 0}</div>
          </div>
        ))}
      </div>

      <div className="card section">
        <h2>Detection engine & infrastructure status</h2>
        <div className="grid-3">
          {ENGINE_LABELS.map(([key, title]) => {
            const info = engines[key] || { status: "unavailable", detail: "Status unavailable" };
            return (
              <div className="card-subtle" key={key}>
                <div className="status-row">
                  <span className="status-title">{title}</span>
                  <span className={`badge ${info.status}`}>{info.status}</span>
                </div>
                <div className="status-detail">{info.detail}</div>
              </div>
            );
          })}
        </div>
      </div>

      <div className="card section">
        <h2>Performance monitoring</h2>
        <div className="grid">
          {perfCards.map(([label, value]) => (
            <div className="card-subtle" key={label}>
              <div className="label">{label}</div>
              <div className="value" style={{ fontSize: 20 }}>{value}</div>
            </div>
          ))}
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <h2>Violations over time</h2>
          {timeline.length === 0 ? (
            <div className="empty">No call history yet.</div>
          ) : (
            <ResponsiveContainer width="100%" height={240}>
              <LineChart data={timeline}>
                <CartesianGrid stroke="#243049" />
                <XAxis dataKey="date" stroke="#8ea0c0" fontSize={12} />
                <YAxis stroke="#8ea0c0" fontSize={12} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Legend />
                <Line type="monotone" dataKey="calls" name="Calls" stroke="#7aa2ff" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="violations" name="Violations" stroke="#ff6b7a" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          )}
        </div>

        <div className="card">
          <h2>Severity distribution</h2>
          {severity.length === 0 ? (
            <div className="empty">No severity data yet.</div>
          ) : (
            <ResponsiveContainer width="100%" height={240}>
              <PieChart>
                <Pie data={severity} dataKey="value" nameKey="name" outerRadius={85} label>
                  {severity.map((_, i) => (
                    <Cell key={i} fill={COLORS[i % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <h2>Policy-wise violations</h2>
          {policy.length === 0 ? (
            <div className="empty">No policy findings recorded.</div>
          ) : (
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={policy}>
                <CartesianGrid stroke="#243049" />
                <XAxis dataKey="name" stroke="#8ea0c0" fontSize={12} />
                <YAxis stroke="#8ea0c0" fontSize={12} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Bar dataKey="value" name="Findings" fill="#3dd6c6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>

        <div className="card">
          <h2>Agent-wise safety performance</h2>
          {agents.length === 0 ? (
            <div className="empty">No agent records yet.</div>
          ) : (
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={agents}>
                <CartesianGrid stroke="#243049" />
                <XAxis dataKey="agent_id" stroke="#8ea0c0" fontSize={11} />
                <YAxis stroke="#8ea0c0" fontSize={12} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Legend />
                <Bar dataKey="safe_calls" name="Safe" stackId="a" fill="#3ecf8e" />
                <Bar dataKey="violations" name="Violations" stackId="a" fill="#ff6b7a" />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <h2>Recent critical incidents</h2>
          {criticalIncidents.length === 0 ? (
            <div className="empty">No critical incidents recorded.</div>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Call</th>
                    <th>Policy</th>
                    <th>Status</th>
                    <th>Reviewer</th>
                  </tr>
                </thead>
                <tbody>
                  {criticalIncidents.map((inc) => (
                    <tr key={inc.id}>
                      <td className="mono">{inc.call_id}</td>
                      <td>{inc.policy_id} · {inc.policy_name}</td>
                      <td><span className={`badge ${inc.status}`}>{inc.status}</span></td>
                      <td>{inc.assigned_reviewer || "unassigned"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="card">
          <h2>Recent audit activity</h2>
          {(data.recent_activity || []).length === 0 ? (
            <div className="empty">No audits yet. Ingest sample calls or run `make demo`.</div>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Call</th>
                    <th>Status</th>
                    <th>Risk</th>
                  </tr>
                </thead>
                <tbody>
                  {data.recent_activity.map((row) => (
                    <tr key={row.call_id}>
                      <td className="mono">{row.call_id}</td>
                      <td><span className={`badge ${row.status}`}>{row.status}</span></td>
                      <td>
                        <span className={`badge ${row.risk_level || ""}`}>{row.risk_level || "pending"}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
