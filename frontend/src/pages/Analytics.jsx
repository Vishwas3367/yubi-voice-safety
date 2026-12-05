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
import { fetchEvaluation, fetchOverview } from "../api";

const COLORS = ["#3dd6c6", "#7aa2ff", "#f5c261", "#ff6b7a", "#3ecf8e"];
const TOOLTIP_STYLE = { backgroundColor: "#121a2b", border: "1px solid #243049", borderRadius: 8, color: "#e7eefc" };

export default function Analytics() {
  const [data, setData] = useState(null);
  const [evalData, setEvalData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([fetchOverview(), fetchEvaluation()])
      .then(([ov, ev]) => {
        setData(ov);
        setEvalData(ev);
      })
      .catch((e) => setError(e.response?.data?.detail || e.message || "Failed to load analytics"));
  }, []);

  if (error) return <div className="error">Could not load analytics. ({error})</div>;
  if (!data) return <div className="muted">Loading analytics…</div>;

  const policy = Object.entries(data.policy_distribution || {}).map(([name, value]) => ({ name, value }));
  const severity = Object.entries(data.severity_distribution || {}).map(([name, value]) => ({ name, value }));
  const agents = data.agent_performance || [];
  const timeline = data.violations_over_time || [];
  const perPolicyEval = evalData?.per_policy
    ? Object.entries(evalData.per_policy).map(([pid, m]) => {
        const prec = m.tp + m.fp ? (m.tp / (m.tp + m.fp)).toFixed(3) : "N/A";
        const rec = m.tp + m.fn ? (m.tp / (m.tp + m.fn)).toFixed(3) : "N/A";
        return { policy_id: pid, tp: m.tp, fp: m.fp, fn: m.fn, precision: prec, recall: rec };
      })
    : [];

  return (
    <div>
      <h1>Analytics</h1>
      <p className="sub">Derived from persisted audit runs. Synthetic evaluation metrics are not production performance.</p>

      <div className="card">
        <h2>Violation trends</h2>
        {timeline.length === 0 ? (
          <div className="empty">No time-series data yet.</div>
        ) : (
          <ResponsiveContainer width="100%" height={240}>
            <LineChart data={timeline}>
              <CartesianGrid stroke="#243049" />
              <XAxis dataKey="date" stroke="#8ea0c0" fontSize={12} />
              <YAxis stroke="#8ea0c0" fontSize={12} />
              <Tooltip contentStyle={TOOLTIP_STYLE} />
              <Legend />
              <Line type="monotone" dataKey="calls" name="Total Calls" stroke="#7aa2ff" strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="violations" name="Violations" stroke="#ff6b7a" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        )}
      </div>

      <div className="grid-2">
        <div className="card">
          <h2>Policy distribution</h2>
          {policy.length === 0 ? (
            <div className="empty">No policy findings recorded.</div>
          ) : (
            <ResponsiveContainer width="100%" height={250}>
              <BarChart data={policy}>
                <CartesianGrid stroke="#243049" />
                <XAxis dataKey="name" stroke="#8ea0c0" fontSize={12} />
                <YAxis stroke="#8ea0c0" fontSize={12} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Bar dataKey="value" name="Confirmed / Unresolved" fill="#3dd6c6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>

        <div className="card">
          <h2>Severity distribution</h2>
          {severity.length === 0 ? (
            <div className="empty">No severity data recorded.</div>
          ) : (
            <ResponsiveContainer width="100%" height={250}>
              <PieChart>
                <Pie data={severity} dataKey="value" nameKey="name" outerRadius={88} label>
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
          <h2>Agent performance (safe vs violations)</h2>
          {agents.length === 0 ? (
            <div className="empty">No agent records available.</div>
          ) : (
            <ResponsiveContainer width="100%" height={250}>
              <BarChart data={agents}>
                <CartesianGrid stroke="#243049" />
                <XAxis dataKey="agent_id" stroke="#8ea0c0" fontSize={11} />
                <YAxis stroke="#8ea0c0" fontSize={12} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Legend />
                <Bar dataKey="safe_calls" name="Safe Calls" stackId="a" fill="#3ecf8e" />
                <Bar dataKey="violations" name="Violations" stackId="a" fill="#ff6b7a" />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>

        <div className="card">
          <h2>Detection precision & recall (ground-truth evaluation)</h2>
          {!evalData || !evalData.available ? (
            <div className="empty">Evaluation dataset not generated yet.</div>
          ) : (
            <div>
              <div className="grid">
                <div className="card-subtle">
                  <div className="kv-label">Precision</div>
                  <div className="value" style={{ fontSize: 22 }}>{evalData.precision}</div>
                </div>
                <div className="card-subtle">
                  <div className="kv-label">Recall</div>
                  <div className="value" style={{ fontSize: 22 }}>{evalData.recall}</div>
                </div>
                <div className="card-subtle">
                  <div className="kv-label">F1 score</div>
                  <div className="value" style={{ fontSize: 22 }}>{evalData.f1}</div>
                </div>
                <div className="card-subtle">
                  <div className="kv-label">Eval calls</div>
                  <div className="value" style={{ fontSize: 22 }}>{evalData.evaluated_calls}</div>
                </div>
              </div>
              {perPolicyEval.length > 0 && (
                <div className="table-wrap" style={{ marginTop: 12 }}>
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Policy</th>
                        <th>TP</th>
                        <th>FP</th>
                        <th>FN</th>
                        <th>Precision</th>
                        <th>Recall</th>
                      </tr>
                    </thead>
                    <tbody>
                      {perPolicyEval.map((r) => (
                        <tr key={r.policy_id}>
                          <td className="mono">{r.policy_id}</td>
                          <td className="mono">{r.tp}</td>
                          <td className="mono">{r.fp}</td>
                          <td className="mono">{r.fn}</td>
                          <td className="mono">{r.precision}</td>
                          <td className="mono">{r.recall}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <p className="muted" style={{ fontSize: 12, marginTop: 10 }}>
                Dataset: {evalData.dataset} · FPR {evalData.false_positive_rate}. Synthetic benchmark only.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
