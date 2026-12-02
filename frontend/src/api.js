// Fired when the server says the session is missing or has ended.
export const SIGNED_OUT = "planner:signed-out";

async function request(path, options = {}) {
  const res = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401) window.dispatchEvent(new Event(SIGNED_OUT));
    const detail = Array.isArray(body.detail)
      ? body.detail.map((d) => d.msg).join("; ")
      : body.detail || res.statusText;
    throw new Error(detail);
  }
  return body;
}

export const api = {
  session: () => request("/session"),
  login: (password) => request("/login", { method: "POST", body: JSON.stringify({ password }) }),
  logout: () => request("/logout", { method: "POST" }),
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
