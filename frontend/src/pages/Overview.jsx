import React, { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Scatter, ScatterChart,
  Tooltip, XAxis, YAxis, ZAxis,
} from "recharts";
import { api } from "../api.js";
import { inr, pct } from "../format.js";
import { BAND_COLORS, BandBadge, Card, ErrorBox, Loading, Stat } from "../components/ui.jsx";

function MatrixTooltip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const a = payload[0].payload;
  return (
    <div className="tt">
      <strong>{a.tag}</strong> · {a.type_label}
      <div>{a.substation}</div>
      <div>Health {a.health_score} ({a.band})</div>
      <div>PoF {pct(a.pof, 2)} / yr · CoF {inr(a.cof_total)}</div>
      <div>Risk {inr(a.risk_inr)} / yr</div>
    </div>
  );
}

export default function Overview() {
  const [summary, setSummary] = useState(null);
  const [assets, setAssets] = useState(null);
  const [error, setError] = useState(null);
  const nav = useNavigate();

  useEffect(() => {
    Promise.all([api.summary(), api.assets()]).then(([s, a]) => {
      setSummary(s);
      setAssets(a);
    }).catch(setError);
  }, []);

  if (error) return <ErrorBox error={error} />;
  if (!summary || !assets) return <Loading />;

  const bandData = Object.entries(summary.bands).map(([band, count]) => ({ band, count }));
  const poor = (summary.bands.HI4 || 0) + (summary.bands.HI5 || 0);
  const bands = ["HI1", "HI2", "HI3", "HI4", "HI5"];

  return (
    <div className="stack">
      <div className="page-head">
        <h1>Fleet overview</h1>
        <span className="muted">Assessed as of {summary.as_of}</span>
      </div>
      <div className="stats">
        <Stat label="Assets" value={summary.asset_count} hint={`${inr(summary.total_replacement_value_inr)} replacement value`} />
        <Stat label="Expected loss (risk)" value={`${inr(summary.total_risk_inr)} / yr`} hint="Σ PoF × CoF" />
        <Stat label="HI4 or HI5" value={poor} hint="Serious deterioration or end of life" />
        <Stat label="Stale test data" value={summary.stale_count} hint="Retest before deciding" />
      </div>

      <div className="grid-2">
        <Card title="Health index distribution">
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={bandData} margin={{ top: 16, right: 8, left: -16, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke="#ececec" />
              <XAxis dataKey="band" tickLine={false} axisLine={false} />
              <YAxis allowDecimals={false} tickLine={false} axisLine={false} />
              <Tooltip cursor={{ fill: "#f4f4f4" }} formatter={(v) => [`${v} assets`, "Count"]} />
              <Bar dataKey="count" radius={[4, 4, 0, 0]} label={{ position: "top", fill: "#444", fontSize: 12 }}>
                {bandData.map((d) => <Cell key={d.band} fill={BAND_COLORS[d.band]} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
          <p className="muted small">CNAIM health score: 0.5 = new, 5.5 = at expected life, 10 = end of life.</p>
        </Card>

        <Card title="Top risks">
          <table className="table compact">
            <thead><tr><th>Asset</th><th>Health</th><th className="num">Risk / yr</th></tr></thead>
            <tbody>
              {summary.top_risks.map((a) => (
                <tr key={a.id} className="clickable" onClick={() => nav(`/assets/${a.id}`)}>
                  <td><strong>{a.tag}</strong><div className="muted small">{a.top_issue || a.type_label}</div></td>
                  <td><BandBadge band={a.band} score={a.health_score} /></td>
                  <td className="num">{inr(a.risk_inr)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <Link to="/plan" className="btn-link">See the maintenance plan →</Link>
        </Card>
      </div>

      <Card title="Risk matrix: probability vs consequence of failure">
        <div className="legend">
          {bands.map((b) => <span key={b}><i style={{ background: BAND_COLORS[b] }} />{b}</span>)}
          <span className="muted small">Both axes log scale. Top right = act first. Click a dot to open the asset.</span>
        </div>
        <ResponsiveContainer width="100%" height={380}>
          <ScatterChart margin={{ top: 10, right: 20, bottom: 30, left: 20 }}>
            <CartesianGrid stroke="#ececec" />
            <XAxis type="number" dataKey="cof_total" scale="log" domain={[2e6, 1e8]}
              ticks={[2e6, 5e6, 1e7, 2e7, 5e7, 1e8]} allowDataOverflow
              tickFormatter={inr} name="CoF" tickLine={false}
              label={{ value: "Consequence of failure (₹)", position: "bottom", offset: 10 }} />
            <YAxis type="number" dataKey="pof" scale="log" domain={[0.001, 0.3]}
              ticks={[0.001, 0.003, 0.01, 0.03, 0.1, 0.3]}
              tickFormatter={(v) => pct(v, 1)} name="PoF" tickLine={false}
              label={{ value: "PoF / year", angle: -90, position: "insideLeft", offset: -5 }} />
            <ZAxis range={[90, 90]} />
            <Tooltip content={<MatrixTooltip />} />
            {bands.map((b) => (
              <Scatter key={b} data={assets.filter((a) => a.band === b)} fill={BAND_COLORS[b]}
                stroke="#fff" strokeWidth={2} onClick={(p) => nav(`/assets/${p.id}`)} cursor="pointer" />
            ))}
          </ScatterChart>
        </ResponsiveContainer>
      </Card>
    </div>
  );
}
