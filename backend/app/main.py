"""
FastAPI Solar Tracker Backend Application
Endpoints:
  - WS   /ws
  - GET  /api/status
  - GET  /api/sensor-data
  - GET  /api/solar-position
  - GET  /api/prediction
  - GET  /api/motors
  - GET  /api/tracker
  - GET  /api/panel
  - GET  /api/config
  - POST /api/config
  - GET  /api/serial/ports
  - POST /api/serial/reconnect
  - POST /api/tracker/start
  - POST /api/tracker/stop
  - POST /api/tracker/mode
  - POST /api/motors/stop
  - POST /api/motors/emergency-reset
  - POST /api/motors/azimuth/left|right|stop
  - POST /api/motors/elevation/up|down|stop
"""
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from .config import settings
from .schemas import ModeRequest, ConfigUpdateRequest, SerialPortRequest
from .serial_manager import SerialManager
from .tracker import tracker_coordinator
from .websocket_manager import ws_manager
from .ml_model import ml_engine
from .telemetry_logger import telemetry_logger

serial_mgr: SerialManager = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("================================================")
    print("AI SOLAR TRACKER BACKEND (UPGRADED SAFETY BUILD)")
    print("================================================")
    print(f"ML Model       : {'LOADED' if ml_engine.is_loaded else 'FAILED'}")
    print(f"Features       : {len(ml_engine.feature_names) if ml_engine.feature_names else 'FAILED'}")
    print(f"Serial Port    : {settings.SERIAL_PORT} @ {settings.BAUD_RATE} baud")
    print(f"Sun Gate       : >= {settings.MIN_SUN_ELEVATION_DEG} deg")
    print(f"MOTOR_ENABLED  : {settings.MOTOR_ENABLED}")
    print("================================================")

    loop = asyncio.get_running_loop()
    tracker_coordinator.set_event_loop(loop)

    global serial_mgr
    serial_mgr = SerialManager(
        on_packet_received=tracker_coordinator.on_esp32_packet,
        on_status_changed=tracker_coordinator.on_serial_status_changed,
        on_notification=tracker_coordinator.on_esp32_notification,
    )
    tracker_coordinator.set_serial_manager(serial_mgr)
    serial_mgr.start()

    yield

    print("\n[BACKEND SHUTDOWN] Halting motors and closing serial port...")
    tracker_coordinator.stop_all(reason="Backend server shutting down")
    if serial_mgr:
        serial_mgr.stop()


app = FastAPI(
    title="AI Solar Tracker IoT Backend",
    description="Real-Time ESP32 Telemetry, pvlib Solar Position (>=30° Gate), 4-LDR Control, ML Inference & Fail-Safe Motors",
    version="3.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# WEBSOCKET ENDPOINT
# ============================================================

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        await websocket.send_json(tracker_coordinator.state.model_dump())
        while True:
            _ = await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)


# ============================================================
# REST QUERY APIS
# ============================================================

@app.get("/api/status")
def get_system_status():
    return {
        "status": tracker_coordinator.state.system.status,
        "status_message": tracker_coordinator.state.system.status_message,
        "mode": tracker_coordinator.state.system.mode,
        "tracking_requested": tracker_coordinator.state.system.tracking_requested,
        "emergency_stop_active": tracker_coordinator.state.system.emergency_stop_active,
        "esp32_connected": tracker_coordinator.state.system.esp32_connected,
        "telemetry_fresh": tracker_coordinator.state.system.telemetry_fresh,
        "model_loaded": tracker_coordinator.state.system.model_loaded,
        "motor_enabled": tracker_coordinator.state.system.motor_enabled,
        "last_update": tracker_coordinator.state.system.last_update,
        "stop": tracker_coordinator.state.stop.model_dump(),
    }


@app.get("/api/tracker")
def get_complete_tracker_state():
    return tracker_coordinator.state.model_dump()


@app.get("/api/sensor-data")
def get_sensor_data():
    return {
        "ldr": tracker_coordinator.state.ldr.model_dump(),
        "sensors": tracker_coordinator.state.sensors.model_dump(),
        "environment": tracker_coordinator.state.environment.model_dump(),
        "electrical": tracker_coordinator.state.electrical.model_dump(),
    }


@app.get("/api/solar-position")
def get_solar_position():
    return tracker_coordinator.state.sun.model_dump()


@app.get("/api/prediction")
def get_prediction():
    return {
        "model_loaded": tracker_coordinator.state.system.model_loaded,
        "prediction": tracker_coordinator.state.ml.model_dump(),
    }


@app.get("/api/motors")
def get_motors():
    return tracker_coordinator.state.motors.model_dump()


@app.get("/api/panel")
def get_panel_position():
    return tracker_coordinator.state.panel.model_dump()


# ============================================================
# CONFIGURATION & SERIAL PORT APIS
# ============================================================

@app.get("/api/config")
def get_config():
    return tracker_coordinator.state.config.model_dump()


@app.post("/api/config")
def update_config(req: ConfigUpdateRequest):
    updated = tracker_coordinator.update_config(req)
    return {"message": "Configuration updated", "config": updated.model_dump()}


@app.get("/api/serial/ports")
def get_serial_ports():
    return {
        "current_port": serial_mgr.port if serial_mgr else settings.SERIAL_PORT,
        "connected": serial_mgr.is_connected if serial_mgr else False,
        "ports": SerialManager.list_available_ports(),
    }


@app.post("/api/serial/reconnect")
def reconnect_serial(req: SerialPortRequest):
    if not serial_mgr:
        raise HTTPException(status_code=503, detail="Serial manager not initialized")
    serial_mgr.switch_port(req.port)
    return {"message": f"Reconnecting serial port to {req.port}"}


# ============================================================
# LOCAL TELEMETRY STORAGE APIS (backend/data/)
# ============================================================

@app.get("/api/data/status")
def get_storage_status():
    return telemetry_logger.get_storage_info()


@app.get("/api/data/latest")
def get_latest_stored_telemetry():
    records = telemetry_logger.get_recent_records(limit=1)
    if not records:
        return {"message": "No telemetry logged yet"}
    return records[0]


@app.get("/api/data/records")
def get_recent_stored_records(limit: int = 50):
    return telemetry_logger.get_recent_records(limit=min(200, max(1, limit)))


@app.get("/api/data/dataset")
def download_ml_dataset():
    path = telemetry_logger.ml_dataset_csv_path
    if not path.exists():
        raise HTTPException(status_code=404, detail="Dataset file not initialized yet")
    return FileResponse(path=str(path), filename="ml_collected_dataset.csv", media_type="text/csv")


# ============================================================
# REST COMMAND APIS
# ============================================================

@app.post("/api/tracker/start")
def start_tracker():
    try:
        tracker_coordinator.start_tracking()
        return {
            "message": tracker_coordinator.state.system.status_message,
            "state": tracker_coordinator.state.system.model_dump(),
        }
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))


@app.post("/api/tracker/stop")
def stop_tracker():
    tracker_coordinator.stop_tracking(reason="Tracking stopped from dashboard")
    return {
        "message": "Tracker stopped",
        "state": tracker_coordinator.state.system.model_dump(),
    }


@app.post("/api/tracker/mode")
def set_tracker_mode(req: ModeRequest):
    try:
        tracker_coordinator.set_mode(req.mode)
        return {
            "message": f"Mode set to {req.mode.upper()}",
            "state": tracker_coordinator.state.system.model_dump(),
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/motors/stop")
def stop_motors():
    tracker_coordinator.stop_all(reason="Emergency Stop from API")
    return {
        "message": "Emergency Stop engaged: all motors halted",
        "motors": tracker_coordinator.state.motors.model_dump(),
    }


@app.post("/api/motors/emergency-reset")
def reset_emergency_stop():
    tracker_coordinator.reset_emergency_stop()
    return {
        "message": "Emergency Stop cleared",
        "state": tracker_coordinator.state.system.model_dump(),
    }


@app.post("/api/motors/reset-rotation")
def reset_rotation_counters():
    tracker_coordinator.reset_rotation_metrics()
    return {
        "message": "Motor rotation counters reset to 0° from current position",
        "motors": tracker_coordinator.state.motors.model_dump(),
    }


@app.post("/api/motors/azimuth/left")
def azimuth_jog_left(duration_ms: int | None = None):
    try:
        clamped_dur = (0 if duration_ms <= 0 else max(50, min(2000, int(duration_ms)))) if duration_ms is not None else None
        tracker_coordinator.manual_jog("azimuth", -1, duration_ms=clamped_dur)
        return tracker_coordinator.state.motors.model_dump()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/motors/azimuth/right")
def azimuth_jog_right(duration_ms: int | None = None):
    try:
        clamped_dur = (0 if duration_ms <= 0 else max(50, min(2000, int(duration_ms)))) if duration_ms is not None else None
        tracker_coordinator.manual_jog("azimuth", 1, duration_ms=clamped_dur)
        return tracker_coordinator.state.motors.model_dump()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/motors/azimuth/stop")
def azimuth_stop():
    try:
        tracker_coordinator.manual_jog("azimuth", 0)
        return tracker_coordinator.state.motors.model_dump()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/motors/elevation/up")
def elevation_jog_up(step: float = 5.0):
    try:
        clamped_step = max(1.0, min(30.0, float(step)))
        tracker_coordinator.manual_jog("elevation", 1, step=clamped_step)
        return tracker_coordinator.state.motors.model_dump()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/motors/elevation/down")
def elevation_jog_down(step: float = 5.0):
    try:
        clamped_step = max(1.0, min(30.0, float(step)))
        tracker_coordinator.manual_jog("elevation", -1, step=clamped_step)
        return tracker_coordinator.state.motors.model_dump()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/motors/elevation/stop")
def elevation_stop():
    try:
        tracker_coordinator.manual_jog("elevation", 0)
        return tracker_coordinator.state.motors.model_dump()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
