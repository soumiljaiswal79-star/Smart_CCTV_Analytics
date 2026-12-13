import PlotlyChart from "../components/PlotlyChart";

export default function OverviewPage({ stats, charts, status }) {
  const timeline = charts?.people_timeline || [];
  const hourly = charts?.hourly_activity || [];
  const categories = charts?.alerts_by_category || [];
  const trends = charts?.event_trends || [];

  const camStatus = status?.camera?.status || stats?.camera_status || "STOPPED";
  const fps = stats?.average_fps ?? status?.fps ?? 0;

  const kpis = [
    { label: "Detected People (Unique)", value: stats?.total_detected_people ?? 0, sub: `${stats?.current_people_in_frame ?? 0} in frame now` },
    { label: "Current Occupancy", value: stats?.current_occupancy ?? 0, sub: "Entries minus exits" },
    { label: "Total Entries", value: stats?.entries ?? 0, sub: "Line crossings in" },
    { label: "Total Exits", value: stats?.exits ?? 0, sub: "Line crossings out" },
    { label: "Intrusion Alerts", value: stats?.intrusion_alerts_total ?? 0, sub: `${stats?.intrusion_count_session ?? 0} this session` },
    { label: "Loitering Alerts", value: stats?.loitering_alerts_total ?? 0, sub: `${stats?.loitering_count_session ?? 0} this session` },
    { label: "Possible Fall Alerts", value: stats?.fall_alerts_total ?? 0, sub: `${stats?.fall_count_session ?? 0} this session` },
    { label: "Camera Status", value: camStatus, sub: `Device: ${(status?.device || "cpu").toUpperCase()}` },
    { label: "Processing FPS", value: fps.toFixed(1), sub: `Inf: ${(stats?.average_inference_ms ?? 0).toFixed(1)} ms | Conf: ${((stats?.average_confidence ?? 0) * 100).toFixed(0)}%` },
  ];

  // Build event trend traces grouped by event_type
  const trendGroups = {};
  trends.forEach((row) => {
    if (!trendGroups[row.event_type]) {
      trendGroups[row.event_type] = { x: [], y: [] };
    }
    trendGroups[row.event_type].x.push(row.bucket);
    trendGroups[row.event_type].y.push(row.count);
  });

  const trendTraces = Object.entries(trendGroups).map(([type, pts]) => ({
    type: "scatter",
    mode: "lines+markers",
    name: type,
    x: pts.x,
    y: pts.y,
  }));

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <div className="kpi-grid">
        {kpis.map((k) => (
          <div className="kpi-card" key={k.label}>
            <div className="kpi-label">{k.label}</div>
            <div className="kpi-value">{k.value}</div>
            <div className="kpi-sub">{k.sub}</div>
          </div>
        ))}
      </div>

      <div className="charts-grid">
        <div className="panel">
          <div className="panel-header">
            <h3 className="panel-title">People Count &amp; Occupancy Over Time</h3>
            <span className="mono" style={{ fontSize: 11, color: "var(--text-muted)" }}>
              Monitored: {(stats?.monitored_seconds ?? 0).toFixed(0)}s
            </span>
          </div>
          <PlotlyChart
            data={[
              {
                type: "scatter",
                mode: "lines",
                name: "In Frame",
                x: timeline.map((p) => p.timestamp),
                y: timeline.map((p) => p.detected_people),
                line: { color: "#3b82f6", width: 2 },
              },
              {
                type: "scatter",
                mode: "lines",
                name: "Occupancy",
                x: timeline.map((p) => p.timestamp),
                y: timeline.map((p) => p.occupancy),
                line: { color: "#22c55e", width: 2 },
              },
            ]}
            layout={{ yaxis: { title: "Count", rangemode: "tozero", gridcolor: "#1e2432" } }}
          />
        </div>

        <div className="panel">
          <div className="panel-header">
            <h3 className="panel-title">Entry vs Exit Flow</h3>
          </div>
          <PlotlyChart
            data={[
              {
                type: "bar",
                x: ["Entries", "Exits", "Occupancy"],
                y: [
                  stats?.entries ?? 0,
                  stats?.exits ?? 0,
                  stats?.current_occupancy ?? 0,
                ],
                marker: {
                  color: ["#22c55e", "#f59e0b", "#3b82f6"],
                },
              },
            ]}
            layout={{ showlegend: false }}
          />
        </div>

        <div className="panel">
          <div className="panel-header">
            <h3 className="panel-title">Stored Events by Category</h3>
          </div>
          <PlotlyChart
            data={[
              {
                type: "bar",
                x: categories.map((c) => c.category),
                y: categories.map((c) => c.count),
                marker: { color: "#60a5fa" },
              },
            ]}
            layout={{ showlegend: false }}
          />
        </div>

        <div className="panel">
          <div className="panel-header">
            <h3 className="panel-title">Hourly Activity (24h Local)</h3>
          </div>
          <PlotlyChart
            data={[
              {
                type: "bar",
                name: "Total Events",
                x: hourly.map((h) => h.hour),
                y: hourly.map((h) => h.events),
                marker: { color: "#3b82f6" },
              },
              {
                type: "bar",
                name: "Security Alerts",
                x: hourly.map((h) => h.hour),
                y: hourly.map((h) => h.alerts),
                marker: { color: "#ef4444" },
              },
            ]}
            layout={{ barmode: "group" }}
          />
        </div>

        <div className="panel span-2">
          <div className="panel-header">
            <h3 className="panel-title">Event Trends (Minute Buckets)</h3>
          </div>
          <PlotlyChart
            height={250}
            data={
              trendTraces.length > 0
                ? trendTraces
                : [{ type: "scatter", mode: "lines", name: "No events yet", x: [], y: [] }]
            }
          />
        </div>
      </div>
    </div>
  );
}
