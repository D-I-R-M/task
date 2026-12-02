import React, { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api.js";
import { inr, pct, TYPE_OPTIONS } from "../format.js";
import { BandBadge, Card, ErrorBox, Loading } from "../components/ui.jsx";

const COLUMNS = [
  ["tag", "Asset"], ["substation", "Substation"], ["age_years", "Age / life"],
  ["health_score", "Health"], ["pof", "PoF / yr"], ["cof_total", "CoF"], ["risk_inr", "Risk / yr"],
];

export default function Inventory() {
  const [params, setParams] = useSearchParams();
  const [rows, setRows] = useState(null);
  const [subs, setSubs] = useState([]);
  const [error, setError] = useState(null);
  const [subsError, setSubsError] = useState(null);
  const [sort, setSort] = useState({ key: "risk_inr", dir: -1 });
  const nav = useNavigate();

  const filters = {
    substation: params.get("substation") || "",
    type: params.get("type") || "",
    band: params.get("band") || "",
    q: params.get("q") || "",
  };

  useEffect(() => { api.substations().then(setSubs).catch(setSubsError); }, []);
  useEffect(() => {
    // Replies can arrive out of order: ignore any for filters no longer shown.
    let current = true;
    api.assets(filters)
      .then((r) => { if (current) { setRows(r); setError(null); } })
      .catch((e) => { if (current) setError(e); });
    return () => { current = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params]);

  const set = (k, v) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v); else next.delete(k);
    setParams(next, { replace: true });
  };

  const sorted = useMemo(() => {
    if (!rows) return null;
    return [...rows].sort((a, b) => {
      const x = a[sort.key], y = b[sort.key];
      return (x > y ? 1 : x < y ? -1 : 0) * sort.dir;
    });
  }, [rows, sort]);

  const toggleSort = (key) => setSort((s) => ({ key, dir: s.key === key ? -s.dir : -1 }));

  return (
    <div className="stack">
      <div className="page-head">
        <h1>Asset inventory</h1>
        <span className="muted">{rows ? `${rows.length} assets` : ""}</span>
      </div>
      <div className="filters">
        <input type="search" placeholder="Search tag, name or make" value={filters.q}
          onChange={(e) => set("q", e.target.value)} aria-label="Search" />
        <select value={filters.substation} onChange={(e) => set("substation", e.target.value)} aria-label="Substation">
          <option value="">All substations</option>
          {subs.map((s) => <option key={s.code} value={s.code}>{s.name}</option>)}
        </select>
        <select value={filters.type} onChange={(e) => set("type", e.target.value)} aria-label="Asset type">
          <option value="">All types</option>
          {TYPE_OPTIONS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </select>
        <select value={filters.band} onChange={(e) => set("band", e.target.value)} aria-label="Health band">
          <option value="">All health bands</option>
          {["HI1", "HI2", "HI3", "HI4", "HI5"].map((b) => <option key={b}>{b}</option>)}
        </select>
      </div>
      <ErrorBox error={error || subsError} />
      <Card>
        {!sorted ? (!error && <Loading />) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  {COLUMNS.map(([k, l]) => (
                    <th key={k} className={["pof", "cof_total", "risk_inr"].includes(k) ? "num sortable" : "sortable"}
                      onClick={() => toggleSort(k)} aria-sort={sort.key === k ? (sort.dir > 0 ? "ascending" : "descending") : "none"}>
                      {l}{sort.key === k ? (sort.dir > 0 ? " ▲" : " ▼") : ""}
                    </th>
                  ))}
                  <th>Main finding</th>
                </tr>
              </thead>
              <tbody>
                {sorted.map((a) => (
                  <tr key={a.id} className="clickable" onClick={() => nav(`/assets/${a.id}`)}>
                    <td><strong>{a.tag}</strong><div className="muted small">{a.name}</div></td>
                    <td>{a.substation}</td>
                    <td className={a.age_years >= a.expected_life_years ? "warn-text" : ""}>
                      {a.age_years.toFixed(0)} / {a.expected_life_years.toFixed(0)} y
                    </td>
                    <td><BandBadge band={a.band} score={a.health_score} /></td>
                    <td className="num">{pct(a.pof, 2)}</td>
                    <td className="num">{inr(a.cof_total)}</td>
                    <td className="num"><strong>{inr(a.risk_inr)}</strong></td>
                    <td className="small">
                      {a.stale && <span className="flag">Stale data</span>}
                      {a.collar_applied && <span className="flag flag-red">Critical test</span>}
                      {a.top_issue || <span className="muted">–</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
