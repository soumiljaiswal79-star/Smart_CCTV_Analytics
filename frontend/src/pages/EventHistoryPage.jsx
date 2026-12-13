import { useEffect, useState } from "react";
import { api } from "../api/client";

const EVENT_TYPES = [
  "ALL",
  "DETECTION",
  "ENTRY",
  "EXIT",
  "INTRUSION",
  "LOITERING",
  "POSSIBLE_FALL",
  "SYSTEM",
];

export default function EventHistoryPage({ onEventsChanged }) {
  const [events, setEvents] = useState([]);
  const [search, setSearch] = useState("");
  const [trackingId, setTrackingId] = useState("");
  const [eventType, setEventType] = useState("ALL");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [selectedEvent, setSelectedEvent] = useState(null);
  const [confirmClear, setConfirmClear] = useState(false);
  const [error, setError] = useState(null);

  const queryParams = {
    search,
    tracking_id: trackingId ? Number(trackingId) : undefined,
    event_type: eventType,
    start_date: startDate || undefined,
    end_date: endDate || undefined,
    limit: 300,
  };

  const loadHistory = async () => {
    try {
      const res = await api.getEvents(queryParams);
      setEvents(res.events || []);
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadHistory();
  }, [eventType, startDate, endDate]);

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    loadHistory();
  };

  const handleClearConfirmed = async () => {
    await api.clearEvents();
    setConfirmClear(false);
    await loadHistory();
    onEventsChanged?.();
  };

  return (
    <div className="panel">
      <div className="panel-header">
        <h3 className="panel-title">Persisted Event History ({events.length})</h3>
        <div className="btn-row">
          <a
            className="btn btn-primary"
            href={api.getExportUrl(queryParams)}
            download="sentinel_events.csv"
            style={{ textDecoration: "none" }}
          >
            Export CSV
          </a>
          <button
            type="button"
            className="btn btn-danger"
            onClick={() => setConfirmClear(true)}
          >
            Clear History
          </button>
        </div>
      </div>

      <form
        onSubmit={handleSearchSubmit}
        className="form-grid"
        style={{ marginBottom: 14, alignItems: "end" }}
      >
        <div className="field">
          <label>Search Description / Keyword</label>
          <input
            type="text"
            value={search}
            placeholder="Search..."
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className="field">
          <label>Tracking ID</label>
          <input
            type="number"
            min="0"
            value={trackingId}
            placeholder="e.g. 1"
            onChange={(e) => setTrackingId(e.target.value)}
          />
        </div>
        <div className="field">
          <label>Event Type</label>
          <select value={eventType} onChange={(e) => setEventType(e.target.value)}>
            {EVENT_TYPES.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label>Start Date</label>
          <input
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
          />
        </div>
        <div className="field">
          <label>End Date</label>
          <input
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
          />
        </div>
        <div className="btn-row">
          <button type="submit" className="btn btn-primary">
            Apply Filters
          </button>
          <button
            type="button"
            className="btn"
            onClick={() => {
              setSearch("");
              setTrackingId("");
              setEventType("ALL");
              setStartDate("");
              setEndDate("");
            }}
          >
            Reset
          </button>
        </div>
      </form>

      {error && <div className="banner-error">{error}</div>}

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Timestamp</th>
              <th>Event Type</th>
              <th>Severity</th>
              <th>Track ID</th>
              <th>Description</th>
              <th>Snapshot</th>
              <th>Details</th>
            </tr>
          </thead>
          <tbody>
            {events.length === 0 ? (
              <tr>
                <td colSpan={8} style={{ textAlign: "center", padding: 24, color: "var(--text-muted)" }}>
                  No events match the selected filters.
                </td>
              </tr>
            ) : (
              events.map((ev) => (
                <tr key={ev.id}>
                  <td className="mono">{ev.id}</td>
                  <td className="mono">{ev.timestamp}</td>
                  <td className="mono">{ev.event_type}</td>
                  <td>
                    <span className={`sev-badge sev-${ev.severity}`}>{ev.severity}</span>
                  </td>
                  <td className="mono">{ev.tracking_id != null ? `#${ev.tracking_id}` : "—"}</td>
                  <td>{ev.description}</td>
                  <td className="mono">{ev.snapshot_path ? "YES" : "NO"}</td>
                  <td>
                    <button
                      type="button"
                      className="btn"
                      onClick={() => setSelectedEvent(ev)}
                    >
                      View
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {selectedEvent && (
        <div className="modal-backdrop" onClick={() => setSelectedEvent(null)}>
          <div className="modal-box" onClick={(e) => e.stopPropagation()}>
            <div className="panel-header">
              <h3 className="panel-title">Event #{selectedEvent.id} Details</h3>
              <button type="button" className="btn" onClick={() => setSelectedEvent(null)}>
                Close
              </button>
            </div>
            <div className="mono" style={{ display: "grid", gap: 6, fontSize: 12, marginBottom: 12 }}>
              <div>Timestamp: {selectedEvent.timestamp}</div>
              <div>Type: {selectedEvent.event_type}</div>
              <div>Severity: {selectedEvent.severity}</div>
              <div>Tracking ID: {selectedEvent.tracking_id ?? "N/A"}</div>
              <div>Acknowledged: {selectedEvent.acknowledged ? "Yes" : "No"}</div>
              <div>Description: {selectedEvent.description}</div>
            </div>
            {selectedEvent.snapshot_path && (
              <img
                src={api.snapshotUrl(selectedEvent.snapshot_path)}
                alt="Evidence snapshot"
                style={{ width: "100%", borderRadius: 4, border: "1px solid var(--border)" }}
              />
            )}
          </div>
        </div>
      )}

      {confirmClear && (
        <div className="modal-backdrop" onClick={() => setConfirmClear(false)}>
          <div className="modal-box" onClick={(e) => e.stopPropagation()}>
            <div className="panel-header">
              <h3 className="panel-title">Confirm Clear Event History</h3>
            </div>
            <p style={{ color: "var(--text-secondary)", marginTop: 0 }}>
              This permanently deletes all stored surveillance events and telemetry samples from SQLite.
            </p>
            <div className="btn-row" style={{ justifyContent: "flex-end" }}>
              <button type="button" className="btn" onClick={() => setConfirmClear(false)}>
                Cancel
              </button>
              <button type="button" className="btn btn-danger" onClick={handleClearConfirmed}>
                Delete All Events
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
