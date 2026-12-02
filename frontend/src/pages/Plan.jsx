import React, { Fragment, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { inr, num } from "../format.js";
import { BandBadge, Card, ErrorBox, Loading, Stat, TierBadge } from "../components/ui.jsx";

function toCsv(plan) {
  const head = ["Year", "Rank", "Tier", "Asset", "Substation", "Type", "Action", "Cost INR",
    "Health before", "Health after", "Risk before INR/yr", "Risk after INR/yr", "Benefit/cost", "Reasons"];
  const rows = plan.years.flatMap((y) => y.items.map((i) => [
    y.year, i.rank, i.tier_label, i.tag, i.substation, i.type_label, i.action_label, i.cost,
    i.health_before, i.health_after ?? "", i.risk_before, i.risk_after, i.bcr ? i.bcr.toFixed(3) : "",
    i.reasons.join(" | "),
  ]));
  return [head, ...rows].map((r) => r.map((c) => `"${String(c).replaceAll('"', '""')}"`).join(",")).join("\n");
}

function download(plan) {
  // The leading byte order mark tells Excel the file is UTF-8 (for ₹, ₂ and ≥).
  const blob = new Blob(["﻿", toCsv(plan)], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `maintenance-plan-${plan.as_of}.csv`;
  a.click();
  URL.revokeObjectURL(a.href);
}

function ItemRow({ i }) {
  const [open, setOpen] = useState(i.rank <= 3);
  return (
    <Fragment>
      <tr className="clickable" onClick={() => setOpen(!open)} aria-expanded={open}>
        <td className="num">{i.rank}</td>
        <td><TierBadge tier={i.tier} label={i.tier_label} /></td>
        <td><Link to={`/assets/${i.asset_id}`} onClick={(e) => e.stopPropagation()}><strong>{i.tag}</strong></Link>
          <div className="muted small">{i.substation}</div></td>
        <td>{i.action_label}</td>
        <td className="num">{inr(i.cost)}</td>
        <td><BandBadge band={i.band_before} score={i.health_before} />
          {i.band_after && <> → <BandBadge band={i.band_after} score={i.health_after} /></>}</td>
        <td className="num">{i.risk_reduction ? inr(i.risk_reduction) : "–"}</td>
        <td className="num">{i.bcr ? num(i.bcr) : "–"}</td>
        <td className="muted">{open ? "▾" : "▸"}</td>
      </tr>
      {open && (
        <tr className="reason-row">
          <td />
          <td colSpan={8}><ol className="reasons">{i.reasons.map((r, k) => <li key={k}>{r}</li>)}</ol></td>
        </tr>
      )}
    </Fragment>
  );
}

export default function Plan() {
  const [budgetCr, setBudgetCr] = useState(3);
  const [years, setYears] = useState(3);
  const [plan, setPlan] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    // Replies can arrive out of order: ignore any for settings no longer shown.
    let current = true;
    const t = setTimeout(() => {
      if (budgetCr <= 0) return;
      api.plan(budgetCr * 1e7, years)
        .then((p) => { if (current) { setPlan(p); setError(null); } })
        .catch((e) => { if (current) setError(e); });
    }, 250);
    return () => { current = false; clearTimeout(t); };
  }, [budgetCr, years]);

  return (
    <div className="stack">
      <div className="page-head">
        <h1>Maintenance &amp; replacement plan</h1>
        {plan && <button className="btn secondary" onClick={() => download(plan)}>Export CSV</button>}
      </div>
      <div className="filters">
        <label className="inline">Annual budget
          <input type="range" min="0.5" max="10" step="0.5" value={budgetCr} onChange={(e) => setBudgetCr(Number(e.target.value))} />
          <strong>₹{budgetCr} Cr</strong>
        </label>
        <label className="inline">Horizon
          <select value={years} onChange={(e) => setYears(Number(e.target.value))}>
            {[1, 2, 3, 4, 5].map((y) => <option key={y} value={y}>{y} year{y > 1 ? "s" : ""}</option>)}
          </select>
        </label>
      </div>
      <p className="muted small">
        Ranking: <strong>Mandatory</strong> (HI5 or a critical test result) first, then <strong>Data gap</strong> (retest
        assets whose data is too old to trust), then <strong>Risk-based</strong> work by benefit/cost = annual risk
        reduction ÷ cost. For each asset the cheapest action that restores health to ≤ 6.0 is chosen. Click a row for the reasoning.
      </p>
      <ErrorBox error={error} />
      {!plan ? (!error && <Loading />) : (
        <>
          <div className="stats">
            <Stat label="Planned spend" value={inr(plan.summary.total_spent)} hint={`${plan.summary.items} work items`} />
            <Stat label="Risk avoided over horizon" value={inr(plan.summary.risk_avoided_over_horizon)} hint="vs doing nothing" />
            <Stat label="Annual risk cut (end state)" value={`${inr(plan.summary.annual_risk_reduction_end_state)} / yr`} />
            <Stat label="Still deferred at end" value={plan.summary.deferred_after_horizon} />
          </div>
          {plan.years.map((y) => (
            <Card key={y.year} title={`${y.year}: ${inr(y.spent)} of ${inr(y.budget)}`}>
              {y.warnings.map((w) => <div key={w} className="warning">⚠ {w}</div>)}
              {y.items.length === 0 ? <p className="muted">No work needed this year.</p> : (
                <div className="table-wrap">
                  <table className="table">
                    <thead><tr><th className="num">#</th><th>Tier</th><th>Asset</th><th>Action</th><th className="num">Cost</th>
                      <th>Health before → after</th><th className="num">Risk cut / yr</th><th className="num">B/C</th><th /></tr></thead>
                    <tbody>{y.items.map((i) => <ItemRow key={`${i.asset_id}-${i.action}`} i={i} />)}</tbody>
                  </table>
                </div>
              )}
              {y.deferred.length > 0 && (
                <details className="deferred">
                  <summary>{y.deferred.length} item(s) deferred: over budget</summary>
                  <ul>{y.deferred.map((i) => (
                    <li key={i.asset_id}><Link to={`/assets/${i.asset_id}`}>{i.tag}</Link>: {i.action_label}, {inr(i.cost)},
                      benefit/cost {i.bcr ? num(i.bcr) : "–"}</li>
                  ))}</ul>
                </details>
              )}
            </Card>
          ))}
          {plan.watch_list.length > 0 && (
            <Card title="Watch list (no spend yet)">
              <ul className="watch">
                {plan.watch_list.map((w) => (
                  <li key={w.asset_id}><Link to={`/assets/${w.asset_id}`}><strong>{w.tag}</strong></Link>{" "}
                    <BandBadge band={w.band_before} score={w.health_before} /> <span className="small">{w.reasons[0]}</span></li>
                ))}
              </ul>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
