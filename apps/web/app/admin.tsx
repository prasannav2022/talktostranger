import { useState, useEffect } from "react";
import { RefreshCw, Undo2 } from "lucide-react";
import { message, request, language } from "./api";
type Row = Record<string, number | null>;
type Policy = {
  weights: Record<string, number>;
  model: string | null;
  percent: number;
};
type Dashboard = {
  config: Policy;
  models: {
    id: string;
    results: {
      weighted_ndcg5: number;
      model_ndcg5: number;
      validation_rows: number;
    };
  }[];
  metrics: {
    overall: Row;
    arms: Record<string, Row>;
    languages: Record<string, Row>;
    acceptance_gap: number | null;
  };
};
const labels: Record<string, string> = {
  offers: "Offers",
  acceptance: "Mutual acceptance",
  median: "Median wait",
  p95: "P95 wait",
  connections: "Connected",
  positive: "Positive feedback",
  repeat: "Repeat connection",
  skips: "Skips",
  blocks: "Blocks",
  reports: "Reports",
  harm: "Block or report",
  responses: "Responses",
};
function fmt(k: string, v: number | null) {
  return v == null
    ? "—"
    : ["offers", "responses"].includes(k)
      ? v
      : ["median", "p95"].includes(k)
        ? v.toFixed(1) + " s"
        : (v * 100).toFixed(1) + "%";
}
export function Admin() {
  const [data, put] = useState<Dashboard>();
  const [policy, set] = useState<Policy>();
  const [status, note] = useState("");
  async function refresh() {
    try {
      const d = await request<Dashboard>("/admin");
      put(d);
      set(d.config);
    } catch (e) {
      note(message(e));
    }
  }
  useEffect(() => {
    void request<Dashboard>("/admin")
      .then((d) => {
        put(d);
        set(d.config);
      })
      .catch((e) => note(message(e)));
  }, []);
  if (!data || !policy) return <p>{status || "Loading insights…"}</p>;
  const { metrics, models } = data;
  const total = Object.values(policy.weights).reduce((n, v) => n + v, 0);
  return (
    <section className="admin">
      <div className="row">
        <h1>Match quality</h1>
        <button onClick={refresh}>
          <RefreshCw size={16} />
          Refresh
        </button>
      </div>
      <p>
        Last 30 days · participant offers with mutual measurement consent. A
        dash means no sample.
      </p>
      <div className="stats">
        {Object.keys(labels).map((k) => (
          <div key={k}>
            <small>{labels[k]}</small>
            <strong>{fmt(k, metrics.overall[k])}</strong>
          </div>
        ))}
      </div>
      <div className="panel">
        <h2>Language fairness & experiments</h2>
        <p>
          Acceptance gap for languages with 30+ offers each ·{" "}
          {fmt("gap", metrics.acceptance_gap)}
        </p>
        <div className="table">
          <table>
            <thead>
              <tr>
                <th>Group</th>
                {Object.values(labels).map((l) => (
                  <th key={l}>{l}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {[
                ...Object.entries(metrics.languages).map(
                  ([k, v]) => [language(k), v] as const,
                ),
                ...Object.entries(metrics.arms),
              ].map(([k, row]) => (
                <tr key={k}>
                  <td>{k}</td>
                  {Object.keys(labels).map((l) => (
                    <td key={l}>{fmt(l, row[l])}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!metrics.overall.offers && <p>No measured offers yet.</p>}
      </div>
      <div className="panel editor">
        <h2>Ranking weights</h2>
        <p>
          Percentages apply to the baseline. Total ·{" "}
          {Math.round(total * 10000) / 100}%
        </p>
        <div className="grid two">
          {Object.entries(policy.weights).map(([key, v]) => (
            <label key={key} className="capitalize">
              {key} %
              <input
                type="number"
                min="0"
                max="100"
                value={Number((100 * v).toFixed(3))}
                onChange={(e) =>
                  set({
                    ...policy,
                    weights: {
                      ...policy.weights,
                      [key]: Number(e.target.value) / 100,
                    },
                  })
                }
              />
            </label>
          ))}
        </div>
        <h3>LightGBM rollout</h3>
        {models.map((m) => (
          <p key={m.id}>
            {m.id.slice(0, 8)} · NDCG@5 · weighted{" "}
            {m.results.weighted_ndcg5.toFixed(3)} / model{" "}
            {m.results.model_ndcg5.toFixed(3)} · {m.results.validation_rows}{" "}
            held-out rows
          </p>
        ))}
        {!models.length && (
          <p>No trained models available. Weighted ranking is active.</p>
        )}
        <div className="grid two">
          <label>
            Ranker
            <select
              value={policy.model || ""}
              onChange={(e) =>
                set({ ...policy, model: e.target.value || null, percent: 0 })
              }
            >
              <option value="">Weighted baseline</option>
              {models.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.id.slice(0, 8)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Model traffic %
            <input
              type="number"
              disabled={!policy.model}
              min={0}
              max={100}
              value={policy.percent}
              onChange={(e) =>
                set({ ...policy, percent: Number(e.target.value) })
              }
            />
          </label>
        </div>
        <div className="actions">
          <button
            className="primary"
            disabled={Math.abs(total - 1) > 0.0000001}
            onClick={async () => {
              try {
                set(await request<Policy>("/admin", "PUT", policy));
                note("Ranking settings saved.");
              } catch (e) {
                note(message(e));
              }
            }}
          >
            Save weights
          </button>
          <button
            onClick={async () => {
              try {
                set(await request<Policy>("/admin/rollback", "POST"));
                note("Weighted baseline restored.");
              } catch (e) {
                note(message(e));
              }
            }}
          >
            <Undo2 size={16} />
            Rollback to weighted
          </button>
        </div>
        <p role="status">{status}</p>
      </div>
    </section>
  );
}
