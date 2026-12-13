import { useEffect, useState } from "react";
import { api } from "../api/client";

export default function SystemSettingsPage({ settings, options, onSaved }) {
  const [form, setForm] = useState(settings || {});
  const [error, setError] = useState(null);
  const [savedMsg, setSavedMsg] = useState(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (settings) setForm(settings);
  }, [settings]);

  const setField = (key, value) => {
    setForm((prev) => ({ ...prev, [key]: value }));
    setSavedMsg(null);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (form.fall_confirmation_sec < 0.4 || form.fall_confirmation_sec > 10.0) {
      setError("Fall confirmation period must be between 0.4 and 10.0 seconds");
      return;
    }
    if (form.fall_torso_angle_threshold < 25 || form.fall_torso_angle_threshold > 85) {
      setError("Torso angle threshold must be between 25 and 85 degrees");
      return;
    }

    setSaving(true);
    setError(null);
    setSavedMsg(null);
    try {
      const res = await api.updateSettings({
        save_snapshots: Boolean(form.save_snapshots),
        sound_alerts_enabled: Boolean(form.sound_alerts_enabled),
        log_level: form.log_level,
        fall_confirmation_sec: Number(form.fall_confirmation_sec),
        fall_torso_angle_threshold: Number(form.fall_torso_angle_threshold),
        fall_aspect_ratio_threshold: Number(form.fall_aspect_ratio_threshold),
        loitering_threshold_sec: Number(form.loitering_threshold_sec),
      });
      onSaved?.(res.settings);
      setSavedMsg("System settings updated.");
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {error && <div className="banner-error">{error}</div>}
      {savedMsg && <div className="banner-ok">{savedMsg}</div>}

      <div className="panel">
        <div className="panel-header">
          <h3 className="panel-title">System, Privacy &amp; Threshold Controls</h3>
          <button type="submit" className="btn btn-primary" disabled={saving}>
            {saving ? "Saving..." : "Save System Settings"}
          </button>
        </div>

        <div style={{ display: "grid", gap: 10, marginBottom: 16 }}>
          <label className="toggle-item" style={{ cursor: "pointer" }}>
            <span>
              <strong>Evidence Snapshot Capture</strong> — Save JPEG frame only when security alert fires (Off = no image storage)
            </span>
            <input
              type="checkbox"
              checked={Boolean(form.save_snapshots)}
              onChange={(e) => setField("save_snapshots", e.target.checked)}
            />
          </label>

          <label className="toggle-item" style={{ cursor: "pointer" }}>
            <span>
              <strong>Audible Alert Sound</strong> — Play local Windows alert tone on Critical / High / Medium alerts
            </span>
            <input
              type="checkbox"
              checked={Boolean(form.sound_alerts_enabled)}
              onChange={(e) => setField("sound_alerts_enabled", e.target.checked)}
            />
          </label>
        </div>

        <div className="form-grid">
          <div className="field">
            <label>Logging Level</label>
            <select
              value={form.log_level || "INFO"}
              onChange={(e) => setField("log_level", e.target.value)}
            >
              {(options?.log_levels || ["DEBUG", "INFO", "WARNING", "ERROR"]).map((lvl) => (
                <option key={lvl} value={lvl}>
                  {lvl}
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label>Fall Confirmation Period (0.4–10.0s)</label>
            <input
              type="number"
              step="0.1"
              min="0.4"
              max="10.0"
              value={form.fall_confirmation_sec ?? 1.5}
              onChange={(e) => setField("fall_confirmation_sec", Number(e.target.value))}
            />
          </div>

          <div className="field">
            <label>Fall Torso Angle Threshold (25–85 deg)</label>
            <input
              type="number"
              step="1"
              min="25"
              max="85"
              value={form.fall_torso_angle_threshold ?? 50}
              onChange={(e) => setField("fall_torso_angle_threshold", Number(e.target.value))}
            />
          </div>

          <div className="field">
            <label>Fall BBox Aspect Ratio Gate (0.6–3.0)</label>
            <input
              type="number"
              step="0.05"
              min="0.6"
              max="3.0"
              value={form.fall_aspect_ratio_threshold ?? 1.1}
              onChange={(e) => setField("fall_aspect_ratio_threshold", Number(e.target.value))}
            />
          </div>
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <h3 className="panel-title">Privacy &amp; Offline Guarantee</h3>
        </div>
        <ul style={{ margin: 0, paddingLeft: 18, color: "var(--text-secondary)", lineHeight: 1.7 }}>
          <li>100% local CPU/CUDA computer vision execution — zero video or telemetry leaves this machine.</li>
          <li>No facial recognition, biometric identification, or identity matching is performed.</li>
          <li>No continuous video recording; snapshots are stored only if explicitly enabled above.</li>
          <li>Loitering is strictly a dwell-time and zone-occupancy indicator.</li>
          <li>Possible fall alerts are labeled as <strong>POSSIBLE FALL DETECTED</strong>, never a confirmed medical diagnosis.</li>
        </ul>
      </div>
    </form>
  );
}
