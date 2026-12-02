import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { inr, PARAM_LABELS } from "../format.js";
import { BandBadge, Card, ErrorBox, Loading } from "../components/ui.jsx";

export default function Method() {
  const [m, setM] = useState(null);
  const [error, setError] = useState(null);
  const [resetMsg, setResetMsg] = useState("");
  const [resetError, setResetError] = useState(null);
  const [resetting, setResetting] = useState(false);
  useEffect(() => { api.meta().then(setM).catch(setError); }, []);
  if (error) return <ErrorBox error={error} />;
  if (!m) return <Loading />;
  const s = m.assumptions;

  const reset = async () => {
    if (!window.confirm("Reset the demo data? Every test result, inspection and maintenance record "
      + "entered since the start will be permanently deleted.")) return;
    setResetting(true);
    setResetMsg("");
    setResetError(null);
    try {
      await api.reset();
      setResetMsg("Demo data restored.");
    } catch (err) {
      setResetError(err);
    } finally {
      setResetting(false);
    }
  };

  return (
    <div className="stack narrow">
      <h1>How the ranking works</h1>
      <Card title="1 · Health score (after Ofgem CNAIM)">
        <ol className="reasons">
          <li><strong>Age → initial health.</strong> H₀ = 0.5·e<sup>b₁·age</sup>, with b₁ = ln(5.5/0.5) ÷ expected life.
            Expected life is shortened for heavy loading (duty factor) and polluted sites. H₀ is capped at 5.5:
            <em> age alone never condemns an asset</em>; only condition evidence can push it further.</li>
          <li><strong>Condition tests → factors.</strong> Each result maps to a factor (&gt;1 worse, &lt;1 better) and
            optionally a <em>collar</em>, a minimum health the result forces (e.g. C₂H₂ &gt; 35 ppm ⇒ health ≥ 7).</li>
          <li><strong>Combine with MMI</strong> (maximum and multiple increment): take the worst factor, add a fraction of the
            second worst. Unlike a weighted average, one bad result can't be diluted by many good ones.</li>
          <li><strong>H = max(H₀ × combined factor, collar)</strong>, clamped to 0.5–10.</li>
        </ol>
        <div className="bands">
          {m.health_bands.map((b) => (
            <div key={b.code}><BandBadge band={b.code} /> ≤ {b.upper > 10 ? 10 : b.upper}: {b.meaning}</div>
          ))}
        </div>
      </Card>
      <Card title="2 · Probability, consequence, risk">
        <p>PoF = K·(1 + CH + (CH)²/2! + (CH)³/3!) with C = {s.c_value} (CNAIM). K per asset type is a calibrated assumption, not CNAIM's GB table values.</p>
        <p>CoF = financial (replacement + emergency premium {s.emergency_replacement_premium * 100} %) + network
          (customers × {s.avg_load_kw_per_customer} kW × outage hours × ₹{s.value_of_lost_load_inr_per_kwh}/kWh; outage hours
          are short when an N-1 backup exists) + safety + environmental (oil × ₹{s.oil_cleanup_inr_per_litre}/L).</p>
        <p><strong>Risk = PoF × CoF</strong>: the expected ₹ loss per year if nothing is done.</p>
      </Card>
      <Card title="3 · Plan">
        <ul className="reasons">
          <li>Intervene when health &gt; {s.intervene_above_h} (HI3 or worse). Pick the cheapest action that brings health to ≤ {s.target_h_after}.</li>
          <li>Mandatory (year 1, even above budget): health &gt; {s.mandatory_above_h} or a collar ≥ {s.mandatory_collar}.</li>
          <li>Stale test data ⇒ retest first, don't spend capital on a guess.</li>
          <li>Everything else funded by benefit/cost until the annual budget (default {inr(s.default_budget_inr)}) runs out;
            the rest rolls over and its risk grows (CNAIM ageing, rate capped at 2×b₁).</li>
        </ul>
      </Card>
      <Card title="Condition inputs by asset type">
        <div className="table-wrap">
          <table className="table compact">
            <thead><tr><th>Type</th><th>Expected life</th><th>Inputs</th><th>Actions</th></tr></thead>
            <tbody>
              {Object.entries(m.asset_types).map(([k, t]) => (
                <tr key={k}>
                  <td>{t.label}</td><td>{t.expected_life} y</td>
                  <td className="small">{t.parameters.map((p) => PARAM_LABELS[p.key] || p.key).join(", ")}; visual inspection; unplanned repairs</td>
                  <td className="small">{t.actions.join(", ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <Card title="DGA limits (IEEE C57.104-2008, Table 1, ppm)">
        <div className="table-wrap">
          <table className="table compact">
            <thead><tr><th>Gas</th><th className="num">Cond. 1 ≤</th><th className="num">Cond. 2 ≤</th><th className="num">Cond. 3 ≤</th><th>Cond. 4</th></tr></thead>
            <tbody>{Object.entries(m.dga_limits).map(([g, l]) => (
              <tr key={g}><td>{PARAM_LABELS[g] || g.toUpperCase()}</td><td className="num">{l[0]}</td><td className="num">{l[1]}</td><td className="num">{l[2]}</td><td>&gt; {l[2]}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </Card>
      <Card title="Demo data">
        <p className="small">All data is synthetic. Restore the original data set after experimenting:</p>
        <ErrorBox error={resetError} />
        <button className="btn secondary" onClick={reset} disabled={resetting}>
          {resetting ? "Resetting…" : "Reset demo data"}
        </button> <span className="muted small">{resetMsg}</span>
      </Card>
    </div>
  );
}
