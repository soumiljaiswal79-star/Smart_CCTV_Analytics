import { useState } from "react";
import { api } from "../api/client";

const MODES = [
  { id: "counting_line", label: "Counting Line (2 pts)", color: "#eab308" },
  { id: "intrusion_zone", label: "Restricted Zone (Polygon)", color: "#ef4444" },
  { id: "loitering_zone", label: "Loitering Zone (Polygon)", color: "#f59e0b" },
];

export default function ZoneEditor({
  countingLine,
  intrusionZone,
  loiteringZone,
  onChange,
}) {
  const [activeMode, setActiveMode] = useState("intrusion_zone");
  const [frameKey, setFrameKey] = useState(() => Date.now());

  const handleSvgClick = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = Number(
      Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width)).toFixed(3)
    );
    const y = Number(
      Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height)).toFixed(3)
    );

    if (activeMode === "counting_line") {
      const next = countingLine.length >= 2 ? [[x, y]] : [...countingLine, [x, y]];
      if (next.length === 2) {
        onChange("counting_line", next);
      } else {
        onChange("counting_line", [next[0], countingLine[1] || next[0]]);
      }
      return;
    }

    const currentPoly =
      activeMode === "intrusion_zone" ? intrusionZone : loiteringZone;
    onChange(activeMode, [...currentPoly, [x, y]]);
  };

  const resetActiveShape = () => {
    if (activeMode === "counting_line") {
      onChange("counting_line", [
        [0.5, 0.1],
        [0.5, 0.9],
      ]);
    } else if (activeMode === "intrusion_zone") {
      onChange("intrusion_zone", []);
    } else {
      onChange("loitering_zone", []);
    }
  };

  const toSvgPoints = (pts) =>
    (pts || []).map((p) => `${p[0] * 640},${p[1] * 480}`).join(" ");

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <div className="btn-row">
        {MODES.map((m) => (
          <button
            key={m.id}
            type="button"
            className={`btn ${activeMode === m.id ? "btn-primary" : ""}`}
            onClick={() => setActiveMode(m.id)}
          >
            {m.label}
          </button>
        ))}
        <button type="button" className="btn" onClick={resetActiveShape}>
          Clear / Reset Active
        </button>
        <button
          type="button"
          className="btn"
          onClick={() => setFrameKey(Date.now())}
        >
          Refresh Frame Snapshot
        </button>
      </div>

      <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
        Click on the canvas to place vertices for{" "}
        <strong className="mono">{activeMode}</strong>. Polygons need at least 3
        points; counting line uses 2 points (start &amp; end).
      </div>

      <div className="zone-canvas-wrap">
        <img
          src={`${api.frameUrl}?t=${frameKey}`}
          alt="Zone calibration frame"
        />
        <svg
          className="zone-canvas-svg"
          viewBox="0 0 640 480"
          onClick={handleSvgClick}
        >
          {loiteringZone.length >= 3 && (
            <polygon
              points={toSvgPoints(loiteringZone)}
              fill="rgba(245, 158, 11, 0.16)"
              stroke="#f59e0b"
              strokeWidth="2"
            />
          )}
          {loiteringZone.map((p, idx) => (
            <circle
              key={`l-${idx}`}
              cx={p[0] * 640}
              cy={p[1] * 480}
              r="4"
              fill="#f59e0b"
            />
          ))}

          {intrusionZone.length >= 3 && (
            <polygon
              points={toSvgPoints(intrusionZone)}
              fill="rgba(239, 68, 68, 0.2)"
              stroke="#ef4444"
              strokeWidth="2"
            />
          )}
          {intrusionZone.map((p, idx) => (
            <circle
              key={`i-${idx}`}
              cx={p[0] * 640}
              cy={p[1] * 480}
              r="4"
              fill="#ef4444"
            />
          ))}

          {countingLine.length === 2 && (
            <>
              <line
                x1={countingLine[0][0] * 640}
                y1={countingLine[0][1] * 480}
                x2={countingLine[1][0] * 640}
                y2={countingLine[1][1] * 480}
                stroke="#eab308"
                strokeWidth="3"
              />
              <circle
                cx={countingLine[0][0] * 640}
                cy={countingLine[0][1] * 480}
                r="5"
                fill="#eab308"
              />
              <circle
                cx={countingLine[1][0] * 640}
                cy={countingLine[1][1] * 480}
                r="5"
                fill="#eab308"
              />
            </>
          )}
        </svg>
      </div>
    </div>
  );
}
