import { useEffect, useState } from "react";
import { api } from "../api/client";

export default function SecurityAlertsPage({ onEventsChanged }) {
  const [events, setEvents] = useState([]);
  const [severityFilter, setSeverityFilter] = useState("ALL");
  const [onlyUnack, setOnlyUnack] = useState(false);
  const [snapshotModal, setSnapshotModal] = useState(null);
  const [error, setError] = useState(null);

  const loadAlerts = async () => {
    try {
      const res = await api.getEvents({
        severity: severityFilter,
        acknowledged: onlyUnack ? false : undefined,
        limit: 150,
      });
      setEvents(res.events || []);
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadAlerts();
    const timer = setInterval(loadAlerts, 3000);
    return () => clearInterval(timer);
  }, [severityFilter, onlyUnack]);

  const handleAck = async (id) => {
    await api.acknowledgeEvent(id, true);
    await loadAlerts();
    onEventsChanged?.();
  };

  const handleAckAll = async () => {
    await api.acknowledgeAllEvents();
    await loadAlerts();
    onEventsChanged?.();
  };

  return (
    <div className="panel">
      <div className="panel-header">
        <h3 className="panel-title">Security Alerts Feed</h3>
        <div className="btn-row" style={{ alignItems: "center" }}>
          <select
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value)}
            style={{
              background: "var(--bg-input)",
              color: "var(--text-primary)",
              border: "1px solid var(--border-strong)",
              borderRadius: 4,
              padding: "6px 8px",
            }}
          >
            <option value="ALL">All Severities</option>
            <option value="CRITICAL">Critical (Possible Fall)</option>
            <option value="HIGH">High (Intrusion)</option>
            <option value="MEDIUM">Medium (Loitering)</option>
            <option value="INFO">Informational</option>
          </select>

          <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12 }}>
            <input
              type="checkbox"
              checked={onlyUnack}
              onChange={(e) => setOnlyUnack(e.target.checked)}
            />
            Unacknowledged only
          </label>

          <button type="button" className="btn btn-primary" onClick={handleAckAll}>
            Acknowledge All
          </button>
        </div>
      </div>

      {error && <div className="banner-error">{error}</div>}

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Timestamp</th>
              <th>Severity</th>
              <th>Type</th>
              <th>Track ID</th>
              <th>Description</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {events.length === 0 ? (
              <tr>
                <td colSpan={7} style={{ color: "var(--text-muted)", textAlign: "center", padding: 24 }}>
                  No matching alerts recorded.
                </td>
              </tr>
            ) : (
              events.map((ev) => (
                <tr key={ev.id}>
                  <td className="mono">{ev.timestamp}</td>
                  <td>
                    <span className={`sev-badge sev-${ev.severity}`}>{ev.severity}</span>
                  </td>
                  <td className="mono">{ev.event_type}</td>
                  <td className="mono">{ev.tracking_id != null ? `#${ev.tracking_id}` : "—"}</td>
                  <td>{ev.description}</td>
                  <td className="mono" style={{ color: ev.acknowledged ? "var(--ok)" : "var(--warn)" }}>
                    {ev.acknowledged ? "ACKNOWLEDGED" : "OPEN"}
                  </td>
                  <td>
                    <div className="btn-row">
                      {!ev.acknowledged && (
                        <button
                          type="button"
                          className="btn"
                          onClick={() => handleAck(ev.id)}
                        >
                          Acknowledge
                        </button>
                      )}
                      {ev.snapshot_path && (
                        <button
                          type="button"
                          className="btn"
                          onClick={() => setSnapshotModal(ev)}
                        >
                          Snapshot
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {snapshotModal && (
        <div className="modal-backdrop" onClick={() => setSnapshotModal(null)}>
          <div className="modal-box" onClick={(e) => e.stopPropagation()}>
            <div className="panel-header">
              <h3 className="panel-title">
                Event #{snapshotModal.id} Snapshot ({snapshotModal.event_type})
              </h3>
              <button type="button" className="btn" onClick={() => setSnapshotModal(null)}>
                Close
              </button>
            </div>
            <img
              src={api.snapshotUrl(snapshotModal.snapshot_path)}
              alt="Event evidence snapshot"
              style={{ width: "100%", borderRadius: 4, border: "1px solid var(--border)" }}
            />
          </div>
        </div>
      )}
    </div>
  );
}
