import React from "react";

const BAND_TEXT = {
  HI1: "Good", HI2: "Monitor", HI3: "Plan", HI4: "Intervene soon", HI5: "End of life",
};

// Status colours always travel with a text label (never colour alone).
export function BandBadge({ band, score }) {
  return (
    <span className={`badge band-${band}`} title={BAND_TEXT[band]}>
      <span className="dot" aria-hidden="true" />
      {band}
      {score != null && <span className="badge-score">{Number(score).toFixed(2)}</span>}
    </span>
  );
}

export function TierBadge({ tier, label }) {
  return <span className={`tier tier-${tier}`}>{label}</span>;
}

export function Stat({ label, value, hint }) {
  return (
    <div className="stat">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      {hint && <div className="stat-hint">{hint}</div>}
    </div>
  );
}

export function Card({ title, actions, children, className = "" }) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <header className="card-head">
          {title && <h2>{title}</h2>}
          {actions}
        </header>
      )}
      {children}
    </section>
  );
}

export function Loading() {
  return <div className="muted pad">Loading…</div>;
}

export function ErrorBox({ error }) {
  return error ? <div className="error">{String(error.message || error)}</div> : null;
}

export const BAND_COLORS = {
  HI1: "#0aac23", HI2: "#fbb315", HI3: "#f18a59", HI4: "#dc3c3d", HI5: "#8f1f20",
};
