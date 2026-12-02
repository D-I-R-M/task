import React, { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  CartesianGrid, Legend, Line, LineChart, ReferenceArea, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { api } from "../api.js";
import { inr, num, PARAM_LABELS, pct } from "../format.js";
import { BAND_COLORS, BandBadge, Card, ErrorBox, Loading, TierBadge } from "../components/ui.jsx";

function HealthPipeline({ a }) {
  return (
    <div className="pipeline">
      <div className="step">
        <div className="step-label">1 · Age</div>
        <div className="step-value">{a.age_years} y</div>
        <div className="muted small">
          of {a.expected_life_years} y adjusted life
          {a.duty_factor !== 1 && ` (duty ×${a.duty_factor})`}
          {a.location_factor !== 1 && ` (location ×${a.location_factor})`}
        </div>
      </div>
      <div className="arrow">→</div>
      <div className="step">
        <div className="step-label">2 · Initial health</div>
        <div className="step-value">{num(a.initial_health)}</div>
        <div className="muted small">0.5·e^(b₁·age), capped at 5.5</div>
      </div>
      <div className="arrow">×</div>
      <div className="step">
        <div className="step-label">3 · Condition (MMI)</div>
        <div className="step-value">×{num(a.combined_factor, 3)}</div>
        <div className="muted small">worst factor + part of the 2nd</div>
      </div>
      <div className="arrow">→</div>
      <div className="step">
        <div className="step-label">4 · Collar</div>
        <div className="step-value">{a.collar ? `≥ ${a.collar}` : "none"}</div>
        <div className="muted small">{a.collar_applied ? "applied: a critical result" : "not binding"}</div>
      </div>
      <div className="arrow">=</div>
      <div className="step result">
        <div className="step-label">Health score</div>
        <div className="step-value"><BandBadge band={a.band} score={a.health_score} /></div>
        <div className="muted small">{a.band_meaning}</div>
      </div>
    </div>
  );
}

function EntryForms({ detail, onSaved }) {
  // Default to the assessment date, not the browser's: with PLANNER_AS_OF pinned,
  // "today" can be after it and the API rejects the reading as a future date.
  const asOf = detail.assessment.as_of;
  const [tab, setTab] = useState("tests");
  const [date, setDate] = useState(asOf);
  const [values, setValues] = useState({});
  const [insp, setInsp] = useState({ score: 2, notes: "" });
  const [maint, setMaint] = useState({ kind: "PREVENTIVE", description: "", cost_inr: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const id = detail.asset.id;

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      let res;
      if (tab === "tests") {
        const vals = Object.fromEntries(Object.entries(values).filter(([, v]) => v !== "").map(([k, v]) => [k, Number(v)]));
        if (!Object.keys(vals).length) throw new Error("Enter at least one result");
        res = await api.addReadings(id, { date, values: vals });
        setValues({});
      } else if (tab === "inspection") {
        res = await api.addInspection(id, { date, score: Number(insp.score), notes: insp.notes });
      } else {
        res = await api.addMaintenance(id, { date, ...maint, cost_inr: Number(maint.cost_inr || 0) });
        setMaint({ kind: "PREVENTIVE", description: "", cost_inr: "" });
      }
      onSaved(res);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="Record field data">
      <div className="tabs" role="tablist">
        {[["tests", "Test results"], ["inspection", "Inspection"], ["maintenance", "Maintenance"]].map(([k, l]) => (
          <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "active" : ""}
            onClick={() => { setTab(k); setError(null); }} type="button">{l}</button>
        ))}
      </div>
      <form onSubmit={submit} className="form">
        <label>Date<input type="date" value={date} max={asOf} onChange={(e) => setDate(e.target.value)} required /></label>
        {tab === "tests" && (
          <div className="form-grid">
            {detail.parameters.map((p) => (
              <label key={p.key}>{PARAM_LABELS[p.key] || p.key} <span className="muted">({p.unit})</span>
                <input type="number" step="any" min="0" value={values[p.key] ?? ""}
                  onChange={(e) => setValues({ ...values, [p.key]: e.target.value })} />
              </label>
            ))}
          </div>
        )}
        {tab === "inspection" && (
          <div className="form-grid">
            <label>Visual score (1 = as new, 5 = severe defects)
              <select value={insp.score} onChange={(e) => setInsp({ ...insp, score: e.target.value })}>
                {[1, 2, 3, 4, 5].map((s) => <option key={s}>{s}</option>)}
              </select>
            </label>
            <label>Notes<input value={insp.notes} maxLength={500} onChange={(e) => setInsp({ ...insp, notes: e.target.value })} /></label>
          </div>
        )}
        {tab === "maintenance" && (
          <div className="form-grid">
            <label>Kind
              <select value={maint.kind} onChange={(e) => setMaint({ ...maint, kind: e.target.value })}>
                <option value="PREVENTIVE">Preventive (planned)</option>
                <option value="CORRECTIVE">Corrective (unplanned repair)</option>
              </select>
            </label>
            <label>Description<input required minLength={3} value={maint.description}
              onChange={(e) => setMaint({ ...maint, description: e.target.value })} /></label>
            <label>Cost (₹)<input type="number" min="0" value={maint.cost_inr}
              onChange={(e) => setMaint({ ...maint, cost_inr: e.target.value })} /></label>
          </div>
        )}
        <ErrorBox error={error} />
        <button className="btn" disabled={busy}>{busy ? "Saving…" : "Save and re-assess"}</button>
      </form>
    </Card>
  );
}

export default function AssetDetail() {
  const { id } = useParams();
  const [d, setD] = useState(null);
  const [error, setError] = useState(null);
  const [param, setParam] = useState(null);
  const [change, setChange] = useState(null);

  const load = useCallback(() => api.asset(id).then((x) => {
    setD(x);
    setError(null);
    setParam((p) => p || Object.keys(x.readings)[0] || null);
  }).catch(setError), [id]);

  useEffect(() => { setD(null); setChange(null); setError(null); load(); }, [load]);

  if (error) return <ErrorBox error={error} />;
  if (!d) return <Loading />;
  const { asset, assessment: a, recommendation: rec } = d;
  const cof = a.cof;

  return (
    <div className="stack">
      <Link to="/assets" className="btn-link">← Inventory</Link>
      <div className="page-head">
        <div>
          <h1>{asset.tag} <BandBadge band={a.band} score={a.health_score} /></h1>
          <div className="muted">{asset.name} · {asset.substation_name} · {asset.make} · {asset.rating} · installed {asset.install_year}</div>
        </div>
      </div>

      {change && (
        <div className="notice" role="status">
          Re-assessed: health {change.before.health_score} ({change.before.band}) → <strong>{change.after.health_score} ({change.after.band})</strong>,
          risk {inr(change.before.risk_inr)} → <strong>{inr(change.after.risk_inr)}</strong> / yr.
        </div>
      )}

      <div className="grid-2">
        <Card title="Recommendation" className="rec">
          <div className="rec-head">
            <div className="rec-action">{rec.action_label}</div>
            {rec.tier && <TierBadge tier={rec.tier} label={{ 1: "Mandatory", 2: "Data gap", 3: "Risk-based" }[rec.tier]} />}
          </div>
          {rec.cost != null && (
            <div className="rec-nums">
              <span>Cost <strong>{inr(rec.cost)}</strong></span>
              {rec.health_after != null && <span>Health {rec.health_before} → <strong>{rec.health_after}</strong></span>}
              {rec.risk_reduction > 0 && <span>Risk cut <strong>{inr(rec.risk_reduction)}/yr</strong></span>}
            </div>
          )}
          <ol className="reasons">{(rec.reasons || d.reasons).map((r, i) => <li key={i}>{r}</li>)}</ol>
        </Card>

        <Card title="Consequence & risk">
          <table className="table compact">
            <tbody>
              <tr><td>Financial</td><td className="num">{inr(cof.financial)}</td></tr>
              <tr><td>Network (customers off supply)</td><td className="num">{inr(cof.network)}</td></tr>
              <tr><td>Safety</td><td className="num">{inr(cof.safety)}</td></tr>
              <tr><td>Environmental</td><td className="num">{inr(cof.environmental)}</td></tr>
              <tr className="total"><td>Consequence of failure</td><td className="num">{inr(cof.total)}</td></tr>
              <tr><td>× Probability of failure</td><td className="num">{pct(a.pof, 2)} / yr</td></tr>
              <tr className="total"><td>= Risk (expected loss)</td><td className="num">{inr(a.risk_inr)} / yr</td></tr>
            </tbody>
          </table>
          <ul className="muted small notes">{cof.notes.map((n) => <li key={n}>{n}</li>)}</ul>
        </Card>
      </div>

      <Card title="Why this health score">
        <HealthPipeline a={a} />
        {Math.abs(a.naive_average_health - a.health_score) > 0.5 && (
          <div className="callout">
            A plain average of the same factors would give <strong>{a.naive_average_health}</strong> instead of{" "}
            <strong>{a.health_score}</strong>. Averaging lets good results hide a bad one; the
            worst-factor-first (MMI) method and collars stop that.
          </div>
        )}
        {a.factors.length === 0 ? <p className="muted">No condition data: health is from age only.</p> : (
          <div className="table-wrap">
            <table className="table compact">
              <thead><tr><th>Group</th><th>Finding</th><th>Evidence</th><th>Date</th><th className="num">Factor</th><th className="num">Collar</th><th>Basis</th></tr></thead>
              <tbody>
                {a.factors.map((f) => (
                  <tr key={f.key} className={f.factor > 1 ? "bad-row" : ""}>
                    <td className="small">{f.group}</td>
                    <td>{f.label}</td>
                    <td className="small">{f.detail}</td>
                    <td className="small">{f.date || "–"}</td>
                    <td className="num">×{f.factor}</td>
                    <td className="num">{f.collar ?? "–"}</td>
                    <td className="small muted">{f.source}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="muted small">{a.freshness.note}</p>
      </Card>

      <div className="grid-2">
        <Card title="Health score history">
          <ResponsiveContainer width="100%" height={260}>
            <LineChart data={d.history} margin={{ top: 8, right: 16, left: -16, bottom: 0 }}>
              <ReferenceArea y1={5.5} y2={6.5} fill={BAND_COLORS.HI3} fillOpacity={0.08} />
              <ReferenceArea y1={6.5} y2={8} fill={BAND_COLORS.HI4} fillOpacity={0.08} />
              <ReferenceArea y1={8} y2={10} fill={BAND_COLORS.HI5} fillOpacity={0.08} />
              <CartesianGrid stroke="#ececec" vertical={false} />
              <XAxis dataKey="date" tickLine={false} fontSize={11} minTickGap={30} />
              <YAxis domain={[0, 10]} ticks={[0.5, 4, 5.5, 6.5, 8, 10]} tickLine={false} fontSize={11} />
              <Tooltip />
              <Legend />
              <Line dataKey="health_score" name="Health score (method)" stroke="#257de0" strokeWidth={2} dot={{ r: 3 }} />
              <Line dataKey="naive_average_health" name="Plain average (for comparison)" stroke="#999" strokeDasharray="4 4" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
          <p className="muted small">Shaded: HI3 / HI4 / HI5 zones. Re-computed at each date new evidence arrived.</p>
        </Card>

        <Card title="Test result trend" actions={
          Object.keys(d.readings).length > 0 && (
            <select value={param || ""} onChange={(e) => setParam(e.target.value)} aria-label="Parameter">
              {Object.keys(d.readings).map((p) => <option key={p} value={p}>{PARAM_LABELS[p] || p}</option>)}
            </select>
          )}>
          {param && d.readings[param] ? (
            <ResponsiveContainer width="100%" height={260}>
              <LineChart data={d.readings[param]} margin={{ top: 8, right: 16, left: -8, bottom: 0 }}>
                <CartesianGrid stroke="#ececec" vertical={false} />
                <XAxis dataKey="date" tickLine={false} fontSize={11} minTickGap={30} />
                <YAxis tickLine={false} fontSize={11} />
                <Tooltip formatter={(v) => [`${v} ${d.parameters.find((p) => p.key === param)?.unit || ""}`, PARAM_LABELS[param]]} />
                <Line dataKey="value" stroke="#257de0" strokeWidth={2} dot={{ r: 4 }} />
              </LineChart>
            </ResponsiveContainer>
          ) : <p className="muted">No test results recorded.</p>}
        </Card>
      </div>

      <EntryForms detail={d} onSaved={(res) => { setChange(res); load(); window.scrollTo({ top: 0, behavior: "smooth" }); }} />

      <div className="grid-2">
        <Card title="Maintenance history">
          <table className="table compact">
            <thead><tr><th>Date</th><th>Kind</th><th>Work</th><th className="num">Cost</th></tr></thead>
            <tbody>
              {d.maintenance.map((m) => (
                <tr key={m.id}>
                  <td className="small">{m.date}</td>
                  <td>{m.kind === "CORRECTIVE" ? <span className="flag flag-red">Corrective</span> : <span className="muted small">Preventive</span>}</td>
                  <td className="small">{m.description}</td>
                  <td className="num small">{inr(m.cost_inr)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
        <Card title="Inspections">
          <table className="table compact">
            <thead><tr><th>Date</th><th>Score</th><th>Notes</th></tr></thead>
            <tbody>
              {d.inspections.map((i) => (
                <tr key={i.id}><td className="small">{i.date}</td><td>{i.score}/5</td><td className="small">{i.notes}</td></tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>
    </div>
  );
}
