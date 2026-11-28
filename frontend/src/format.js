// Indian number formatting: lakh (1e5) and crore (1e7).
export function inr(v) {
  if (v == null) return "–";
  const a = Math.abs(v);
  if (a >= 1e7) return `₹${(v / 1e7).toFixed(2)} Cr`;
  if (a >= 1e5) return `₹${(v / 1e5).toFixed(1)} L`;
  return `₹${Math.round(v).toLocaleString("en-IN")}`;
}
export const pct = (v, d = 1) => (v == null ? "–" : `${(v * 100).toFixed(d)} %`);
export const num = (v, d = 2) => (v == null ? "–" : Number(v).toFixed(d));

export const PARAM_LABELS = {
  h2: "Hydrogen H₂", ch4: "Methane CH₄", c2h2: "Acetylene C₂H₂", c2h4: "Ethylene C₂H₄",
  c2h6: "Ethane C₂H₆", co: "Carbon monoxide CO", bdv_kv: "Breakdown voltage",
  moisture_ppm: "Moisture in oil", acidity_mgkoh: "Acidity", furan_2fal_ppm: "Furan 2-FAL",
  sf6_pressure_pct: "SF₆ pressure", contact_resistance_pct: "Contact resistance",
  operations_pct: "Operations vs rated", tan_delta_pct: "tan δ", ir_gohm: "Insulation resistance",
  thermo_delta_t_c: "Thermography ΔT", capacity_pct: "Capacity (discharge test)",
  internal_resistance_increase_pct: "Internal resistance rise",
};

export const TYPE_OPTIONS = [
  ["POWER_TRANSFORMER", "Power transformer"],
  ["CIRCUIT_BREAKER", "Circuit breaker"],
  ["INSTRUMENT_TRANSFORMER", "CT / PT"],
  ["ISOLATOR", "Isolator"],
  ["BATTERY_BANK", "Station battery"],
];
