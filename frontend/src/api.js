async function request(path, options = {}) {
  const res = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(body.detail)
      ? body.detail.map((d) => d.msg).join("; ")
      : body.detail || res.statusText;
    throw new Error(detail);
  }
  return body;
}

export const api = {
  meta: () => request("/meta"),
  summary: () => request("/summary"),
  substations: () => request("/substations"),
  assets: (params = {}) => {
    const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString();
    return request(`/assets${q ? `?${q}` : ""}`);
  },
  asset: (id) => request(`/assets/${id}`),
  plan: (budget, years) => request(`/plan?budget=${budget}&years=${years}`),
  addReadings: (id, body) => request(`/assets/${id}/readings`, { method: "POST", body: JSON.stringify(body) }),
  addInspection: (id, body) => request(`/assets/${id}/inspections`, { method: "POST", body: JSON.stringify(body) }),
  addMaintenance: (id, body) => request(`/assets/${id}/maintenance`, { method: "POST", body: JSON.stringify(body) }),
  reset: () => request("/reset", { method: "POST" }),
};
