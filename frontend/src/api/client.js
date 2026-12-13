const API_BASE = "";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const payload = await res.json();
      if (payload?.detail) {
        message =
          typeof payload.detail === "string"
            ? payload.detail
            : JSON.stringify(payload.detail);
      }
    } catch {
      // ignore non-json error bodies
    }
    throw new Error(message);
  }

  const contentType = res.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    return res.json();
  }
  return res.text();
}

export const api = {
  getHealth: () => request("/api/health"),
  getStatus: () => request("/api/status"),
  getStats: () => request("/api/stats"),
  getCharts: (limitPoints = 120) =>
    request(`/api/charts?limit_points=${limitPoints}`),

  getEvents: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "" && v !== "ALL") {
        qs.set(k, String(v));
      }
    });
    return request(`/api/events?${qs.toString()}`);
  },

  acknowledgeEvent: (id, acknowledged = true) =>
    request(`/api/events/${id}/acknowledge`, {
      method: "POST",
      body: JSON.stringify({ acknowledged }),
    }),

  acknowledgeAllEvents: () =>
    request("/api/events/acknowledge-all", { method: "POST" }),

  clearEvents: () =>
    request("/api/events?confirm=true", { method: "DELETE" }),

  getExportUrl: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "" && v !== "ALL") {
        qs.set(k, String(v));
      }
    });
    return `/api/events/export?${qs.toString()}`;
  },

  getSettings: (probeCameras = false) =>
    request(`/api/settings?probe_cameras=${probeCameras}`),

  updateSettings: (settings) =>
    request("/api/settings", {
      method: "PUT",
      body: JSON.stringify(settings),
    }),

  startCamera: () => request("/api/control/start", { method: "POST" }),
  stopCamera: () => request("/api/control/stop", { method: "POST" }),
  resetCounters: () => request("/api/control/reset-counters", { method: "POST" }),

  updateToggles: (toggles) =>
    request("/api/control/toggles", {
      method: "POST",
      body: JSON.stringify(toggles),
    }),

  streamUrl: "/api/stream",
  frameUrl: "/api/frame.jpg",
  snapshotUrl: (filename) => `/api/snapshots/${encodeURIComponent(filename)}`,
};
