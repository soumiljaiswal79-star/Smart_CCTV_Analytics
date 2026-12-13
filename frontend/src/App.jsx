import { useEffect, useState } from "react";
import { api } from "./api/client";
import OverviewPage from "./pages/OverviewPage";
import LiveSurveillancePage from "./pages/LiveSurveillancePage";
import SecurityAlertsPage from "./pages/SecurityAlertsPage";
import EventHistoryPage from "./pages/EventHistoryPage";
import CameraSettingsPage from "./pages/CameraSettingsPage";
import SystemSettingsPage from "./pages/SystemSettingsPage";

const NAV_ITEMS = [
  { id: "overview", label: "Overview" },
  { id: "live", label: "Live Surveillance" },
  { id: "alerts", label: "Security Alerts" },
  { id: "history", label: "Event History" },
  { id: "camera", label: "Camera Settings" },
  { id: "system", label: "System Settings" },
];

export default function App() {
  const [activeTab, setActiveTab] = useState("overview");
  const [status, setStatus] = useState(null);
  const [stats, setStats] = useState(null);
  const [charts, setCharts] = useState(null);
  const [settings, setSettings] = useState(null);
  const [options, setOptions] = useState(null);
  const [apiError, setApiError] = useState(null);

  const refreshTelemetry = async () => {
    try {
      const [st, sa, ch] = await Promise.all([
        api.getStatus(),
        api.getStats(),
        api.getCharts(120),
      ]);
      setStatus(st);
      setStats(sa);
      setCharts(ch);
      setApiError(null);
    } catch (err) {
      setApiError(err.message || "Backend API unreachable");
    }
  };

  const loadSettings = async () => {
    try {
      const res = await api.getSettings(false);
      setSettings(res.settings);
      setOptions(res.options);
    } catch (err) {
      setApiError(err.message);
    }
  };

  useEffect(() => {
    refreshTelemetry();
    loadSettings();
    const timer = setInterval(refreshTelemetry, 2000);
    return () => clearInterval(timer);
  }, []);

  const handleStartCamera = async () => {
    try {
      const res = await api.startCamera();
      setStatus(res.status);
      await refreshTelemetry();
    } catch (err) {
      setApiError(err.message);
    }
  };

  const handleStopCamera = async () => {
    try {
      const res = await api.stopCamera();
      setStatus(res.status);
      await refreshTelemetry();
    } catch (err) {
      setApiError(err.message);
    }
  };

  const handleResetCounters = async () => {
    try {
      await api.resetCounters();
      await refreshTelemetry();
    } catch (err) {
      setApiError(err.message);
    }
  };

  const handleToggleSetting = async (key, value) => {
    try {
      const res = await api.updateToggles({ [key]: value });
      setSettings(res.settings);
      setStatus(res.status);
    } catch (err) {
      setApiError(err.message);
    }
  };

  const camStatus = status?.camera?.status || "STOPPED";
  const camOk = camStatus === "RUNNING";
  const openAlerts = stats?.unacknowledged_events ?? 0;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-box">
          <h1 className="brand-title">SENTINEL AI</h1>
          <div className="brand-sub">LOCAL SURVEILLANCE v1.0</div>
        </div>

        <nav className="nav-list">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`nav-btn ${activeTab === item.id ? "active" : ""}`}
              onClick={() => setActiveTab(item.id)}
            >
              <span>{item.label}</span>
              {item.id === "alerts" && openAlerts > 0 && (
                <span className="mono" style={{ fontSize: 11, color: "var(--warn)" }}>
                  {openAlerts}
                </span>
              )}
            </button>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div className={`status-pill ${camOk ? "ok" : camStatus === "ERROR" || camStatus === "DISCONNECTED" ? "critical" : "warn"}`}>
            <span className="dot" />
            CAM: {camStatus}
          </div>
          <div className="status-pill">
            DEV: {(status?.device || "cpu").toUpperCase()} | {(status?.fps ?? 0).toFixed(1)} FPS
          </div>
          {status?.pipeline_running ? (
            <button type="button" className="btn btn-danger" onClick={handleStopCamera}>
              Stop Camera
            </button>
          ) : (
            <button type="button" className="btn btn-ok" onClick={handleStartCamera}>
              Start Camera
            </button>
          )}
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <h2 className="topbar-title">
            {NAV_ITEMS.find((n) => n.id === activeTab)?.label}
          </h2>
          <div className="topbar-telemetry">
            <span className="status-pill">OCC: {stats?.current_occupancy ?? 0}</span>
            <span className="status-pill">ALERTS: {stats?.total_alerts ?? 0}</span>
            <span className="status-pill">
              {status?.pipeline_running ? "PIPELINE RUNNING" : "PIPELINE STANDBY"}
            </span>
          </div>
        </header>

        <main className="page-content">
          {apiError && (
            <div className="banner-error">
              <span>Backend / Telemetry Error: {apiError}</span>
            </div>
          )}

          {status?.camera?.last_error && (
            <div className="banner-error">
              <span>Camera Status ({camStatus}): {status.camera.last_error}</span>
            </div>
          )}

          {activeTab === "overview" && (
            <OverviewPage stats={stats} charts={charts} status={status} />
          )}
          {activeTab === "live" && (
            <LiveSurveillancePage
              status={status}
              stats={stats}
              settings={settings}
              onStartCamera={handleStartCamera}
              onStopCamera={handleStopCamera}
              onResetCounters={handleResetCounters}
              onToggleSetting={handleToggleSetting}
            />
          )}
          {activeTab === "alerts" && (
            <SecurityAlertsPage onEventsChanged={refreshTelemetry} />
          )}
          {activeTab === "history" && (
            <EventHistoryPage onEventsChanged={refreshTelemetry} />
          )}
          {activeTab === "camera" && (
            <CameraSettingsPage
              settings={settings}
              options={options}
              onSaved={(next) => {
                setSettings(next);
                refreshTelemetry();
              }}
            />
          )}
          {activeTab === "system" && (
            <SystemSettingsPage
              settings={settings}
              options={options}
              onSaved={(next) => {
                setSettings(next);
                refreshTelemetry();
              }}
            />
          )}
        </main>
      </div>
    </div>
  );
}
