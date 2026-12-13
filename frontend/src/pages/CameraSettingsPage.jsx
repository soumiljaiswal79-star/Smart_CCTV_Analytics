import { useEffect, useState } from "react";
import { api } from "../api/client";
import ZoneEditor from "../components/ZoneEditor";

const RESOLUTIONS = [
  { label: "640 x 480 (Default)", w: 640, h: 480 },
  { label: "320 x 240 (Fast CPU)", w: 320, h: 240 },
  { label: "800 x 600", w: 800, h: 600 },
  { label: "1280 x 720 (HD)", w: 1280, h: 720 },
];

export default function CameraSettingsPage({ settings, options, onSaved }) {
  const [form, setForm] = useState(settings || {});
  const [cameras, setCameras] = useState(options?.available_cameras || [0]);
  const [error, setError] = useState(null);
  const [savedMsg, setSavedMsg] = useState(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (settings) setForm(settings);
  }, [settings]);

  useEffect(() => {
    if (options?.available_cameras) setCameras(options.available_cameras);
  }, [options]);

  const setField = (key, value) => {
    setForm((prev) => ({ ...prev, [key]: value }));
    setSavedMsg(null);
  };

  const handleScanCameras = async () => {
    try {
      const res = await api.getSettings(true);
      setCameras(res.options?.available_cameras || [0]);
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleToggleClass = (cls) => {
    if (cls === "person") return;
    const curr = form.enabled_classes || ["person"];
    const next = curr.includes(cls) ? curr.filter((c) => c !== cls) : [...curr, cls];
    setField("enabled_classes", next);
  };

  const validateLocal = () => {
    if (form.confidence_threshold < 0.1 || form.confidence_threshold > 0.95) {
      return "Confidence threshold must be between 0.10 and 0.95";
    }
    if (form.target_fps < 1 || form.target_fps > 60) {
      return "Target FPS must be between 1 and 60";
    }
    if (form.loitering_threshold_sec < 3 || form.loitering_threshold_sec > 3600) {
      return "Loitering threshold must be between 3 and 3600 seconds";
    }
    if (!form.counting_line || form.counting_line.length !== 2) {
      return "Counting line requires exactly 2 points";
    }
    if (!form.intrusion_zone || form.intrusion_zone.length < 3) {
      return "Restricted intrusion zone requires at least 3 polygon vertices";
    }
    if (!form.loitering_zone || form.loitering_zone.length < 3) {
      return "Loitering zone requires at least 3 polygon vertices";
    }
    return null;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    const clientErr = validateLocal();
    if (clientErr) {
      setError(clientErr);
      return;
    }

    setSaving(true);
    setError(null);
    setSavedMsg(null);
    try {
      const payload = {
        camera_index: Number(form.camera_index),
        frame_width: Number(form.frame_width),
        frame_height: Number(form.frame_height),
        camera_fps: Number(form.camera_fps),
        model_name: form.model_name,
        pose_model_name: form.pose_model_name,
        device: form.device,
        confidence_threshold: Number(form.confidence_threshold),
        iou_threshold: Number(form.iou_threshold),
        inference_size: Number(form.inference_size),
        frame_skip: Number(form.frame_skip),
        target_fps: Number(form.target_fps),
        enabled_classes: form.enabled_classes,
        track_high_thresh: Number(form.track_high_thresh),
        track_buffer: Number(form.track_buffer),
        match_thresh: Number(form.match_thresh),
        counting_line: form.counting_line,
        counting_invert_direction: Boolean(form.counting_invert_direction),
        intrusion_zone: form.intrusion_zone,
        loitering_zone: form.loitering_zone,
        loitering_threshold_sec: Number(form.loitering_threshold_sec),
      };
      const res = await api.updateSettings(payload);
      onSaved?.(res.settings);
      setSavedMsg("Camera and analytics settings saved and applied.");
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const dev = options?.device_info || {};
  const resolutionValue = `${form.frame_width || 640}x${form.frame_height || 480}`;

  return (
    <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {error && <div className="banner-error">{error}</div>}
      {savedMsg && <div className="banner-ok">{savedMsg}</div>}

      <div className="panel">
        <div className="panel-header">
          <h3 className="panel-title">Camera &amp; Model Configuration</h3>
          <div className="btn-row">
            <button type="button" className="btn" onClick={handleScanCameras}>
              Scan Cameras
            </button>
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? "Saving..." : "Save & Apply Settings"}
            </button>
          </div>
        </div>

        <div className="form-grid">
          <div className="field">
            <label>Webcam Device Index (Detected: {cameras.join(", ")})</label>
            <input
              type="number"
              min="0"
              max="16"
              value={form.camera_index ?? 0}
              onChange={(e) => setField("camera_index", Number(e.target.value))}
            />
          </div>

          <div className="field">
            <label>Capture Resolution</label>
            <select
              value={resolutionValue}
              onChange={(e) => {
                const [w, h] = e.target.value.split("x").map(Number);
                setForm((prev) => ({ ...prev, frame_width: w, frame_height: h }));
              }}
            >
              {RESOLUTIONS.map((r) => (
                <option key={r.label} value={`${r.w}x${r.h}`}>
                  {r.label}
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label>Detection Model</label>
            <select
              value={form.model_name || "yolov8n.pt"}
              onChange={(e) => setField("model_name", e.target.value)}
            >
              {(options?.detection_models || ["yolov8n.pt", "yolov8s.pt"]).map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label>Pose Model (Fall Detection)</label>
            <select
              value={form.pose_model_name || "yolov8n-pose.pt"}
              onChange={(e) => setField("pose_model_name", e.target.value)}
            >
              {(options?.pose_models || ["yolov8n-pose.pt", "yolov8s-pose.pt"]).map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label>Compute Device</label>
            <select
              value={form.device || "auto"}
              onChange={(e) => setField("device", e.target.value)}
            >
              <option value="auto">auto ({dev.active_device || "cpu"})</option>
              <option value="cpu">cpu</option>
              <option value="cuda" disabled={!dev.cuda_available}>
                cuda {dev.cuda_available ? "" : "(not available)"}
              </option>
            </select>
          </div>

          <div className="field">
            <label>Confidence Threshold (0.10–0.95)</label>
            <input
              type="number"
              step="0.05"
              min="0.10"
              max="0.95"
              value={form.confidence_threshold ?? 0.45}
              onChange={(e) => setField("confidence_threshold", Number(e.target.value))}
            />
          </div>

          <div className="field">
            <label>Inference Size (px)</label>
            <select
              value={form.inference_size ?? 480}
              onChange={(e) => setField("inference_size", Number(e.target.value))}
            >
              <option value={320}>320 (Fastest CPU)</option>
              <option value={480}>480 (Balanced)</option>
              <option value={640}>640 (High Detail)</option>
            </select>
          </div>

          <div className="field">
            <label>Target Processing FPS (1–60)</label>
            <input
              type="number"
              min="1"
              max="60"
              value={form.target_fps ?? 15}
              onChange={(e) => setField("target_fps", Number(e.target.value))}
            />
          </div>

          <div className="field">
            <label>Frame Skip (1 = Every Frame)</label>
            <input
              type="number"
              min="1"
              max="15"
              value={form.frame_skip ?? 1}
              onChange={(e) => setField("frame_skip", Number(e.target.value))}
            />
          </div>

          <div className="field">
            <label>Loitering Threshold (Seconds)</label>
            <input
              type="number"
              min="3"
              max="3600"
              step="1"
              value={form.loitering_threshold_sec ?? 30}
              onChange={(e) => setField("loitering_threshold_sec", Number(e.target.value))}
            />
          </div>

          <div className="field">
            <label>ByteTrack Buffer (Frames)</label>
            <input
              type="number"
              min="5"
              max="300"
              value={form.track_buffer ?? 30}
              onChange={(e) => setField("track_buffer", Number(e.target.value))}
            />
          </div>

          <div className="field">
            <label>Counting Direction</label>
            <select
              value={form.counting_invert_direction ? "invert" : "normal"}
              onChange={(e) => setField("counting_invert_direction", e.target.value === "invert")}
            >
              <option value="normal">Standard</option>
              <option value="invert">Inverted</option>
            </select>
          </div>
        </div>

        <div style={{ marginTop: 14 }}>
          <div style={{ fontSize: 12, color: "var(--text-secondary)", marginBottom: 6 }}>
            Detected Hardware: <span className="mono">{dev.device_name || "CPU"}</span> | CUDA:{" "}
            <span className="mono">{dev.cuda_available ? "Available" : "Unavailable (CPU mode)"}</span>{" "}
            | PyTorch: <span className="mono">{dev.torch_version}</span>
          </div>
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <h3 className="panel-title">Monitored Object Classes (Person Prioritized)</h3>
        </div>
        <div className="btn-row">
          {(options?.classes || ["person"]).map((cls) => {
            const active = (form.enabled_classes || []).includes(cls);
            return (
              <label key={cls} className="toggle-item" style={{ gap: 8, cursor: cls === "person" ? "default" : "pointer" }}>
                <span>{cls}</span>
                <input
                  type="checkbox"
                  checked={active}
                  disabled={cls === "person"}
                  onChange={() => handleToggleClass(cls)}
                />
              </label>
            );
          })}
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <h3 className="panel-title">Counting Line &amp; Analytics Zones</h3>
        </div>
        <ZoneEditor
          countingLine={form.counting_line || [[0.5, 0.1], [0.5, 0.9]]}
          intrusionZone={form.intrusion_zone || []}
          loiteringZone={form.loitering_zone || []}
          onChange={(key, value) => setField(key, value)}
        />
      </div>
    </form>
  );
}
