"""FastAPI route definitions for SENTINEL AI."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response, StreamingResponse

from api.schemas import AcknowledgeSchema, SettingsUpdateSchema, TogglesUpdateSchema
from config import (
    AVAILABLE_DETECTION_MODELS,
    AVAILABLE_POSE_MODELS,
    DEFAULT_MONITORED_CLASSES,
    VALID_LOG_LEVELS,
    get_device_info,
)
from core.camera import probe_available_cameras
from core.pipeline import SurveillancePipeline

router = APIRouter(prefix="/api", tags=["sentinel"])


def _get_pipeline(request: Request) -> SurveillancePipeline:
    pipeline = getattr(request.app.state, "pipeline", None)
    if pipeline is None:
        raise HTTPException(status_code=503, detail="Surveillance pipeline not initialized")
    return pipeline


@router.get("/health")
def health(request: Request) -> dict[str, Any]:
    pipeline = _get_pipeline(request)
    status = pipeline.get_status()
    return {
        "ok": True,
        "pipeline_running": status["pipeline_running"],
        "camera_status": status["camera"]["status"],
        "camera_error": status["camera"]["last_error"],
        "device_info": status["device_info"],
    }


@router.get("/status")
def get_status(request: Request) -> dict[str, Any]:
    pipeline = _get_pipeline(request)
    return pipeline.get_status()


@router.get("/stats")
def get_stats(request: Request) -> dict[str, Any]:
    pipeline = _get_pipeline(request)
    stats = pipeline.analytics.get_live_stats()
    stats["camera_status"] = pipeline.camera.get_health()["status"]
    stats["camera_error"] = pipeline.camera.get_health()["last_error"]
    stats["pipeline_running"] = pipeline.get_status()["pipeline_running"]
    stats["device"] = pipeline.detector.device
    return stats


@router.get("/charts")
def get_charts(request: Request, limit_points: int = Query(default=120, ge=10, le=500)) -> dict[str, Any]:
    pipeline = _get_pipeline(request)
    series = pipeline.repository.get_chart_series(limit_points=limit_points)
    stats = pipeline.analytics.get_live_stats()
    return {
        **series,
        "entry_exit_totals": {
            "entries": stats["entries"],
            "exits": stats["exits"],
            "occupancy": stats["current_occupancy"],
        },
    }


@router.get("/stream")
async def stream_mjpeg(request: Request) -> StreamingResponse:
    """Stream annotated live surveillance frames as MJPEG without blocking CV capture."""
    pipeline = _get_pipeline(request)

    async def frame_generator():
        last_seq = 0
        while True:
            if await request.is_disconnected():
                break
            packet = await asyncio.to_thread(pipeline.frame_buffer.get, last_seq, 0.5)
            if packet is None:
                latest = pipeline.frame_buffer.get_latest()
                if latest is None:
                    await asyncio.sleep(0.05)
                    continue
                packet = latest
            else:
                last_seq = packet.sequence_id

            header = (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n"
                + f"Content-Length: {len(packet.jpeg_bytes)}\r\n\r\n".encode("ascii")
            )
            yield header + packet.jpeg_bytes + b"\r\n"
            await asyncio.sleep(0.01)

    return StreamingResponse(
        frame_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@router.get("/frame.jpg")
def latest_frame_jpeg(request: Request) -> Response:
    pipeline = _get_pipeline(request)
    packet = pipeline.frame_buffer.get_latest()
    if packet is None:
        raise HTTPException(status_code=404, detail="No frame available")
    return Response(
        content=packet.jpeg_bytes,
        media_type="image/jpeg",
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


@router.get("/events")
def list_events(
    request: Request,
    event_type: str | None = None,
    severity: str | None = None,
    tracking_id: int | None = None,
    search: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    acknowledged: bool | None = None,
    limit: int = Query(default=200, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    pipeline = _get_pipeline(request)
    items = pipeline.repository.query_events(
        event_type=event_type,
        severity=severity,
        tracking_id=tracking_id,
        search=search,
        start_date=start_date,
        end_date=end_date,
        acknowledged=acknowledged,
        limit=limit,
        offset=offset,
    )
    counts = pipeline.repository.count_events()
    return {"events": items, "counts": counts}


@router.post("/events/{event_id}/acknowledge")
def acknowledge_event(
    request: Request, event_id: int, body: AcknowledgeSchema
) -> dict[str, Any]:
    pipeline = _get_pipeline(request)
    updated = pipeline.repository.acknowledge_event(event_id, body.acknowledged)
    if not updated:
        raise HTTPException(status_code=404, detail=f"Event {event_id} not found")
    return {"ok": True, "id": event_id, "acknowledged": body.acknowledged}


@router.post("/events/acknowledge-all")
def acknowledge_all_events(request: Request) -> dict[str, Any]:
    pipeline = _get_pipeline(request)
    count = pipeline.repository.acknowledge_all()
    return {"ok": True, "acknowledged_count": count}


@router.get("/events/export")
def export_events_csv(
    request: Request,
    event_type: str | None = None,
    severity: str | None = None,
    tracking_id: int | None = None,
    search: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> Response:
    pipeline = _get_pipeline(request)
    csv_text = pipeline.repository.export_csv(
        event_type=event_type,
        severity=severity,
        tracking_id=tracking_id,
        search=search,
        start_date=start_date,
        end_date=end_date,
    )
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="sentinel_events.csv"'},
    )


@router.delete("/events")
def clear_events(
    request: Request,
    confirm: bool = Query(default=False),
) -> dict[str, Any]:
    if not confirm:
        raise HTTPException(
            status_code=400,
            detail="Explicit confirmation (confirm=true) is required to clear event history",
        )
    pipeline = _get_pipeline(request)
    deleted = pipeline.repository.clear_events()
    return {"ok": True, "deleted": deleted}


@router.get("/snapshots/{filename}")
def get_snapshot(request: Request, filename: str) -> FileResponse:
    pipeline = _get_pipeline(request)
    safe_name = Path(filename).name
    if safe_name != filename:
        raise HTTPException(status_code=400, detail="Invalid snapshot filename")
    full_path = Path(pipeline.config.snapshots_dir) / safe_name
    if not full_path.exists() or not full_path.is_file():
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return FileResponse(path=full_path, media_type="image/jpeg")


@router.get("/settings")
def get_settings(request: Request, probe_cameras: bool = False) -> dict[str, Any]:
    pipeline = _get_pipeline(request)
    cameras = probe_available_cameras(4) if probe_cameras else [pipeline.config.camera_index]
    return {
        "settings": pipeline.config.to_dict(),
        "options": {
            "detection_models": list(AVAILABLE_DETECTION_MODELS),
            "pose_models": list(AVAILABLE_POSE_MODELS),
            "classes": list(DEFAULT_MONITORED_CLASSES),
            "log_levels": list(VALID_LOG_LEVELS),
            "available_cameras": cameras,
            "device_info": get_device_info(),
        },
    }


@router.put("/settings")
def update_settings(request: Request, payload: SettingsUpdateSchema) -> dict[str, Any]:
    pipeline = _get_pipeline(request)
    updates = payload.model_dump(exclude_none=True)
    try:
        updated = pipeline.update_settings(updates)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"ok": True, "settings": updated.to_dict()}


@router.post("/control/start")
def start_camera(request: Request) -> dict[str, Any]:
    pipeline = _get_pipeline(request)
    status = pipeline.start_camera()
    return {"ok": status["camera"]["status"] == "RUNNING", "status": status}


@router.post("/control/stop")
def stop_camera(request: Request) -> dict[str, Any]:
    pipeline = _get_pipeline(request)
    status = pipeline.stop_camera()
    return {"ok": True, "status": status}


@router.post("/control/reset-counters")
def reset_counters(request: Request) -> dict[str, Any]:
    pipeline = _get_pipeline(request)
    pipeline.reset_counters()
    return {"ok": True, "stats": pipeline.analytics.get_live_stats()}


@router.post("/control/toggles")
def update_toggles(request: Request, payload: TogglesUpdateSchema) -> dict[str, Any]:
    pipeline = _get_pipeline(request)
    updates = payload.model_dump(exclude_none=True)
    updated = pipeline.update_settings(updates)
    return {"ok": True, "settings": updated.to_dict(), "status": pipeline.get_status()}
