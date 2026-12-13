# SENTINEL AI — Offline Intelligent CCTV Surveillance System

## 1. Introduction
**SENTINEL AI** is a local, offline-capable intelligent CCTV surveillance application designed for Windows 11 laptops and desktops with standard webcams. It executes genuine end-to-end computer vision, multi-object tracking, spatial analytics, temporal pose-based fall analysis, SQLite event persistence, and a real-time FastAPI + React monitoring dashboard entirely on the local machine.

## 2. Problem Statement
Conventional webcam security utilities either stream footage to paid cloud servers (creating privacy risks, recurring fees, and internet dependency) or merely record raw video without automated situational awareness. Operators need an offline, privacy-preserving system that turns a standard webcam into an intelligent monitor capable of tracking individuals anonymously by transient tracking ID, counting foot traffic, flagging restricted-zone entries, monitoring dwell durations, and detecting potential fall postures in real time.

## 3. Objectives
- Perform 100% local, offline computer vision with zero external API calls or cloud data transmission.
- Detect objects and prioritize people using Ultralytics YOLOv8 (`yolov8n.pt` default, `yolov8s.pt` optional) with runtime CPU/CUDA selection.
- Maintain persistent tracking IDs across frames using ByteTrack.
- Deliver real-time spatial and temporal analytics: virtual-line people counting, polygon restricted-zone intrusion detection, dwell-time loitering monitoring, and multi-factor pose-based possible-fall detection.
- Persist deduplicated events and telemetry in SQLite with indexed queries and CSV export.
- Provide a clean, dark-minimalist React + Plotly operations dashboard served directly from FastAPI.

## 4. Key Features
- **Object Detection (YOLOv8):** Configurable confidence threshold, inference resolution, frame skipping, per-class filtering (person prioritized), and live FPS / inference-latency telemetry.
- **Persistent Tracking (ByteTrack):** Assigns stable tracking IDs above bounding boxes, retains bounded trajectory history, and exposes configurable ByteTrack thresholds.
- **Virtual-Line People Counting:** Directional entry/exit counting using persistent tracking IDs with hysteresis and cooldown to prevent double-counting on boundary jitter, plus occupancy tracking and counter reset.
- **Restricted-Zone Intrusion:** Configurable polygon region triggered on a person's bottom-center foot point entering the polygon, with translucent red overlay, optional Windows audible beep, and one-alert-per-episode deduplication.
- **Loitering Monitoring:** Configurable polygon region and adjustable dwell threshold (default `30s`). Measures per-ID dwell duration objectively as a time-and-location indicator only (never infers intent or identity) and alerts once per continuous episode.
- **Possible Fall Detection (YOLOv8-Pose):** Combines 17-keypoint torso angle, upper/lower body proportions, bounding-box geometry, and temporal posture history across consecutive frames. Distinguishes sitting and bending from lying, enforces a configurable confirmation window, never relies on single-frame aspect ratio, and always reports **`POSSIBLE FALL DETECTED`**.
- **Privacy First:** Zero facial recognition, zero biometric identity matching, no continuous video recording, and evidence snapshots disabled by default unless explicitly enabled by the administrator.

## 5. Technology Stack
- **Computer Vision & ML:** Python 3.11+ (verified on Python 3.15.0), Ultralytics YOLOv8, YOLOv8-Pose, ByteTrack (`lap`), OpenCV, PyTorch, NumPy, Pandas
- **Backend & Persistence:** FastAPI, Uvicorn, Pydantic, SQLite (WAL mode with timestamp/event-type indexes)
- **Frontend Dashboard:** React 18, Vite, Plotly (`plotly.js-dist-min`), Custom Dark Minimalist CSS

## 6. Architecture
```
SENTINEL_AI/
├── app.py                   # FastAPI app factory, CORS, lifespan, SPA static serving
├── main.py                  # CLI entry point launching Uvicorn
├── config.py                # Validated settings, runtime CPU/CUDA detection, persistence
├── config.example.py        # Reference configuration template
├── requirements.txt         # Python package dependencies
├── setup.bat                # Automated Windows 11 setup & model pre-download
├── run.bat                  # One-click application launcher
├── core/
│   ├── camera.py            # Windows DirectShow/OpenCV capture + disconnect recovery
│   ├── detector.py          # YOLOv8 detection, ByteTrack tracking, YOLOv8-Pose matching
│   ├── tracker.py           # ByteTrack YAML generation & trajectory history
│   ├── processor.py         # Frame processing pipeline & JPEG rendering
│   └── pipeline.py          # Background worker thread & bounded LatestFrameBuffer
├── analytics/
│   ├── people_counter.py    # Virtual-line crossing counter & anti-jitter dedup
│   ├── intrusion_detector.py# Foot-point polygon intrusion & episode tracking
│   ├── loitering_detector.py# Dwell-time tracker & episode alert logic
│   ├── fall_detector.py     # Multi-factor temporal pose fall classifier
│   └── analytics_engine.py  # Metrics aggregation & batched SQLite event flushing
├── database/
│   ├── db.py                # Thread-safe SQLite manager (WAL, indexes)
│   ├── models.py            # EventType, Severity, SurveillanceEvent dataclass
│   └── event_repository.py  # Deduplication, filtering, aggregations, pandas CSV export
├── api/
│   ├── schemas.py           # Pydantic request validation schemas
│   └── routes.py            # MJPEG stream, stats, charts, events, settings, control
├── utils/
│   ├── alert_manager.py     # Non-blocking Windows audible alerts with cooldown
│   ├── helpers.py           # Geometry math & size-1 LatestFrameBuffer
│   ├── image_utils.py       # OpenCV overlays, skeleton rendering, snapshots
│   └── logger.py            # Rotating file & console logger
├── frontend/                # React dashboard (Overview, Live, Alerts, History, Settings)
├── models/                  # Local YOLOv8 weights (yolov8n.pt, yolov8n-pose.pt)
├── data/                    # SQLite database (sentinel.db) & settings.json
├── logs/                    # Rotating application logs (sentinel.log)
├── snapshots/               # Optional evidence JPEGs (only if admin enables)
└── tests/                   # Automated pytest unit & API tests
```

## 7. Installation & Environment Setup
### Prerequisites
- Windows 11 (64-bit)
- Python 3.11+ (tested on Python 3.15.0)
- Node.js 18+ and npm
- Integrated or USB webcam (e.g., Logitech C310)

### Automated Setup
Run the included Windows setup script from `SENTINEL_AI`:
```bat
setup.bat
```
This creates `.venv`, installs `requirements.txt`, downloads `yolov8n.pt` and `yolov8n-pose.pt` into `models/`, installs frontend npm packages, and builds `frontend/dist`.

### Manual Setup
```bat
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
cd frontend && npm install && npm run build && cd ..
```

## 8. Model Download
Running `setup.bat` automatically downloads `yolov8n.pt` and `yolov8n-pose.pt` into `models/`. Once cached inside `models/`, SENTINEL AI operates completely offline with no internet connection required. Optional larger models (`yolov8s.pt`, `yolov8s-pose.pt`) can also be placed in `models/` or selected in Camera Settings when online for initial download.

## 9. Execution
Launch the full backend + dashboard using:
```bat
run.bat
```
Or run directly from the virtual environment:
```bat
.venv\Scripts\python.exe main.py --open-browser
```
Open `http://127.0.0.1:8000` in your browser if it does not open automatically.

## 10. Dashboard Usage
- **Overview:** Real-time KPI tiles (unique detected people, occupancy, entries, exits, intrusion/loitering/fall counts, camera status, FPS) and Plotly charts (people count over time, entry vs. exit, category breakdown, 24-hour activity, event trends).
- **Live Surveillance:** MJPEG live video feed with bounding boxes, tracking IDs, zones, counting line, FPS/inference telemetry, Start/Immediate Shutdown controls, Counter Reset, and live toggles.
- **Security Alerts:** Chronological alert feed color-coded by severity (`CRITICAL`, `HIGH`, `MEDIUM`, `INFO`) with individual and bulk acknowledgment and snapshot inspection.
- **Event History:** Search by keyword or tracking ID, filter by event type and date range, inspect full event details, export filtered records to CSV, and clear history with confirmation.
- **Camera Settings:** Select webcam index (with camera scan), resolution, YOLOv8/Pose models, CPU/CUDA device, confidence/IoU/skip/FPS limits, monitored classes, ByteTrack parameters, loitering threshold, and an interactive visual canvas for placing the counting line, restricted polygon, and loitering polygon.
- **System Settings:** Toggle optional alert snapshots, toggle audible sound alerts, set logging level, and tune validated fall-detection thresholds.

## 11. Configuration
Persistent user overrides are saved automatically to `data/settings.json`. See `config.example.py` for the full schema. All numeric ranges and normalized `[0.0, 1.0]` zone coordinates are validated on both the React frontend and FastAPI Pydantic schemas.

## 12. Testing
Run the full automated unit and API test suite:
```bat
.venv\Scripts\python.exe -m pytest -v
```
Tests cover:
- `tests/test_detector.py`: runtime CPU/CUDA selection, config validation, YOLOv8 inference & class filtering
- `tests/test_counter.py`: directional entry/exit counting, double-counting prevention on boundary jitter, reset
- `tests/test_intrusion.py`: foot-point polygon triggering, episode deduplication, toggle behavior
- `tests/test_loitering.py`: dwell threshold enforcement, single alert per continuous episode, exit reset
- `tests/test_fall.py`: sitting/bending vs. lying discrimination, rejection of single-frame aspect-ratio triggers, temporal confirmation, `"POSSIBLE FALL DETECTED"` output
- `tests/test_database.py`: SQLite indexes, deduplication, persistence across restarts, pandas CSV export, FastAPI validation & clear-confirmation endpoints

## 13. Troubleshooting
- **Camera fails to open or shows `ERROR`/`DISCONNECTED`:** Verify no other application (Zoom, Teams, Windows Camera) holds exclusive access to the webcam, check Windows Privacy Settings -> Camera permissions, or run **Scan Cameras** in Camera Settings to try another device index.
- **Low FPS on CPU:** Lower `Inference Size` to `320` in Camera Settings, increase `Frame Skip` to `2`, or keep `yolov8n.pt` selected instead of `yolov8s.pt`.
- **No audible alarm:** Ensure `Audible Alert Sound` is enabled in System Settings and Windows audio is unmuted (`winsound.Beep` requires Windows audio services).

## 14. Limitations
- CPU-only systems (e.g., Intel UHD 630 without discrete NVIDIA CUDA GPU) process `yolov8n.pt` + `yolov8n-pose.pt` at ~12–18 FPS at `480px` inference resolution; heavy multi-person scenes or `yolov8s.pt` will lower FPS accordingly.
- Severe occlusion, extreme low-light conditions, or top-down ceiling camera angles where shoulders/hips overlap can reduce pose keypoint accuracy for fall classification.
- People counting assumes persons traverse across the configured virtual line segment with visible center points.

## 15. Future Enhancements
- Multi-camera RTSP/USB channel switcher with per-camera zone profiles.
- OpenVINO / ONNX Runtime export option for accelerated Intel integrated GPU inference.
- Scheduled retention cleanup policies for aged SQLite event records and optional snapshots.
