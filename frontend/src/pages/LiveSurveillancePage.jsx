import { useState } from "react";
import { api } from "../api/client";

export default function LiveSurveillancePage({
  status,
  stats,
  settings,
  onStartCamera,
  onStopCamera,
  onResetCounters,
  onToggleSetting,
}) {
  const [streamSalt, setStreamSalt] = useState(1);
  const cam = status?.camera || {};
  const isRunning = Boolean(status?.pipeline_running);
  const camActive = cam.status === "RUNNING";
  const activeTracks = status?.active_tracks || [];

  const toggles = [
    { key: "detection_enabled", label: "Object Detection (YOLOv8)" },
    { key: "tracking_enabled", label: "Person Tracking (ByteTrack)" },
    { key: "alerts_enabled", label: "Security Alerts Engine" },
    { key: "counting_enabled", label: "Virtual Line Counting" },
    { key: "intrusion_enabled", label: "Restricted-Zone Intrusion" },
    { key: "loitering_enabled", label: "Loitering Dwell Monitor" },
    { key: "fall_detection_enabled", label: "Possible Fall Detection (Pose)" },
    { key: "sound_alerts_enabled", label: "Audible Alarm" },
    { key: "save_snapshots", label: "Save Alert Snapshots" },
  ];

  const handleStart = async () => {
    await onStartCamera();
    setStreamSalt((s) => s + 1);
  };

  return (
    <div className="surveillance-grid">
      <div className="panel">
        <div className="panel-header">
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <h3 className="panel-title">Live Camera Feed</h3>
            <span className={`status-pill ${camActive ? "ok" : cam.status === "ERROR" || cam.status === "DISCONNECTED" ? "critical" : "warn"}`}>
              <span className="dot" />
              {camActive ? "CAMERA ACTIVE" : cam.status || "STOPPED"}
            </span>
          </div>
          <div className="btn-row">
            <button
              type="button"
              className="btn btn-ok"
              disabled={isRunning}
              onClick={handleStart}
            >
              Start Camera
            </button>
            <button
              type="button"
              className="btn btn-danger"
              disabled={!isRunning}
              onClick={onStopCamera}
            >
              Immediate Shutdown
            </button>
            <button
              type="button"
              className="btn"
              onClick={onResetCounters}
            >
              Reset Counters
            </button>
          </div>
        </div>

        {cam.last_error && (
          <div className="banner-error" style={{ marginBottom: 12 }}>
            <span>Camera Error: {cam.last_error}</span>
          </div>
        )}

        <div className="video-frame-wrap">
          <img
            className="video-feed"
            src={`${api.streamUrl}?s=${streamSalt}`}
            alt="SENTINEL AI Live Surveillance Feed"
          />
        </div>

        <div
          className="mono"
          style={{
            marginTop: 10,
            display: "flex",
            justifyContent: "space-between",
            flexWrap: "wrap",
            gap: 10,
            fontSize: 12,
            color: "var(--text-secondary)",
          }}
        >
          <span>Device: {(status?.device || "cpu").toUpperCase()}</span>
          <span>FPS: {(status?.fps ?? 0).toFixed(1)}</span>
          <span>Inference: {(status?.inference_ms ?? 0).toFixed(1)} ms</span>
          <span>In Frame: {stats?.current_people_in_frame ?? 0} people</span>
          <span>Entries: {stats?.entries ?? 0} | Exits: {stats?.exits ?? 0} | Occ: {stats?.current_occupancy ?? 0}</span>
        </div>
      </div>

      <div className="controls-stack">
        <div className="panel">
          <div className="panel-header">
            <h3 className="panel-title">Pipeline Controls</h3>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {toggles.map((t) => {
              const checked = Boolean(settings?.[t.key]);
              return (
                <label className="toggle-item" key={t.key} style={{ cursor: "pointer" }}>
                  <span>{t.label}</span>
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={(e) => onToggleSetting(t.key, e.target.checked)}
                  />
                </label>
              );
            })}
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <h3 className="panel-title">Active Tracked IDs ({activeTracks.length})</h3>
          </div>
          {activeTracks.length === 0 ? (
            <div style={{ color: "var(--text-muted)", fontSize: 12 }}>
              No active tracks currently in view.
            </div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Class</th>
                    <th>Age</th>
                  </tr>
                </thead>
                <tbody>
                  {activeTracks.map((tr) => (
                    <tr key={tr.track_id}>
                      <td className="mono">#{tr.track_id}</td>
                      <td>{tr.class_name}</td>
                      <td className="mono">{tr.age_sec}s</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
