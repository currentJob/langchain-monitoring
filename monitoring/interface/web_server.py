"""FastAPI + WebSocket 기반 실시간 웹 모니터링 서버 (다중 설비 지원)."""

import asyncio
import json
import logging
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Set

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from monitoring.application.graph import build_graph
from monitoring.application.pipeline import run_analysis
from monitoring.domain.sensor import evaluate_sensor, overall_status
from monitoring.infrastructure.log import setup_logging
from monitoring.infrastructure.repository import get_repository
from monitoring.interface.stream import next_reading
from monitoring.settings import (
    ANALYSIS_COOLDOWN,
    BUFFER_SECONDS,
    CURRENT_CRITICAL,
    CURRENT_WARNING,
    TEMP_CRITICAL,
    TEMP_WARNING,
    VIB_CRITICAL,
    VIB_WARNING,
)

_logger = logging.getLogger(__name__)
_SENSOR_INTERVAL = 1.0


# ── 설비 정의 ──────────────────────────────────────────────────────────────
@dataclass
class _EquipmentDef:
    id: str
    name: str = ""
    type: str = ""
    location: str = ""


def _load_equipment(
    config_file: str | None,
    ids: list[str] | None,
) -> list[_EquipmentDef]:
    if config_file:
        path = Path(config_file)
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8"))
            return [_EquipmentDef(**item) for item in raw]
        _logger.warning("설비 설정 파일 없음: %s — CLI 설비 ID 사용", config_file)
    return [_EquipmentDef(id=eid) for eid in (ids or ["PRESS-01"])]


# ── WebSocket 연결 관리 ────────────────────────────────────────────────────
class _ConnectionManager:
    def __init__(self) -> None:
        self._clients: Set[WebSocket] = set()
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def add(self, ws: WebSocket) -> None:
        with self._lock:
            self._clients.add(ws)

    def remove(self, ws: WebSocket) -> None:
        with self._lock:
            self._clients.discard(ws)

    def broadcast(self, message: dict) -> None:
        if self._loop is None:
            return
        payload = json.dumps(message, ensure_ascii=False)
        asyncio.run_coroutine_threadsafe(self._send_all(payload), self._loop)

    async def _send_all(self, payload: str) -> None:
        with self._lock:
            clients = set(self._clients)
        dead: Set[WebSocket] = set()
        for ws in clients:
            try:
                await ws.send_text(payload)
            except Exception:
                dead.add(ws)
        if dead:
            with self._lock:
                self._clients -= dead


# ── 설비 모니터링 코어 ────────────────────────────────────────────────────
class _MonitoringCore:
    def __init__(
        self,
        equipment_id: str,
        cooldown: int,
        sensor_interval: float,
        cm: _ConnectionManager,
    ) -> None:
        self.equipment_id    = equipment_id
        self.cooldown        = cooldown
        self.sensor_interval = sensor_interval
        self._cm             = cm

        self._buf: deque           = deque(maxlen=BUFFER_SECONDS)
        self._lock                 = threading.Lock()
        self._running              = False
        self._pending: dict | None = None
        self._last_at: float       = 0.0

        self._interrupt_event    = threading.Event()
        self._interrupt_response = False

        self._app = build_graph()
        self._stats = {
            "start_time":      time.time(),
            "readings":        0,
            "warnings":        0,
            "criticals":       0,
            "analyses":        0,
            "analysis_errors": 0,
        }

    # ── 모든 메시지에 equipment_id 자동 태깅 ────────────────────────────
    def _broadcast(self, msg: dict) -> None:
        self._cm.broadcast({**msg, "equipment_id": self.equipment_id})

    # ── 인간 승인 ──────────────────────────────────────────────────────
    def _request_approval(self, interrupt_value: dict) -> bool:
        self._interrupt_event.clear()
        self._interrupt_response = False
        self._broadcast({"type": "interrupt", "value": interrupt_value})
        answered = self._interrupt_event.wait(timeout=60)
        if not answered:
            self._broadcast({"type": "interrupt_timeout"})
            return False
        return self._interrupt_response

    def approve(self, approved: bool) -> None:
        self._interrupt_response = approved
        self._interrupt_event.set()

    # ── 분석 스레드 ────────────────────────────────────────────────────
    def _do_analysis(
        self,
        temp: float, vib: float, current: float,
        status: str, buf: list,
    ) -> None:
        _logger.warning(
            "[%s] %s: TEMP=%.1f°C VIB=%.2f CUR=%.1fA (분석 시작)",
            self.equipment_id, status, temp, vib, current,
        )
        try:
            result = run_analysis(
                self._app, self.equipment_id,
                temp, vib, current, buf,
                on_interrupt=self._request_approval,
            )
            self._stats["analyses"] += 1
            report = (result or {}).get("report", "")
            self._broadcast({"type": "analysis_done", "status": status, "report": report})
        except Exception as exc:
            self._stats["analysis_errors"] += 1
            _logger.error("[%s] 분석 오류: %s", self.equipment_id, exc, exc_info=True)
            self._broadcast({"type": "analysis_error", "error": str(exc)})
        finally:
            with self._lock:
                pending       = self._pending
                self._pending = None
                if pending is not None:
                    self._running = True
                else:
                    self._running = False
                    self._last_at = time.time()

            if pending is not None:
                self._broadcast(
                    {"type": "analysis_start", "status": pending["status"], "chained": True}
                )
                threading.Thread(
                    target=self._do_analysis,
                    args=(
                        pending["temp"], pending["vib"], pending["current"],
                        pending["status"], pending["buf"],
                    ),
                    daemon=True,
                ).start()

    # ── 센서 루프 (별도 스레드) ────────────────────────────────────────
    def sensor_loop(self) -> None:
        last_read_at       = 0.0
        temp, vib, current = 60.0, 3.2, 25.0

        while True:
            now = time.time()

            if now - last_read_at >= self.sensor_interval:
                temp, vib, current = next_reading()
                self._buf.append(
                    {"temperature": temp, "vibration": vib, "current": current}
                )
                last_read_at = now
                self._stats["readings"] += 1

            temp_s = evaluate_sensor(temp,    TEMP_WARNING,    TEMP_CRITICAL)
            vib_s  = evaluate_sensor(vib,     VIB_WARNING,     VIB_CRITICAL)
            cur_s  = evaluate_sensor(current, CURRENT_WARNING, CURRENT_CRITICAL)
            status = overall_status(temp_s, vib_s, cur_s)

            with self._lock:
                running = self._running

            elapsed = now - self._stats["start_time"]
            self._broadcast({
                "type":             "sensor",
                "timestamp":        datetime.now().strftime("%H:%M:%S"),
                "temp":             temp,
                "vib":              vib,
                "current":          current,
                "temp_s":           temp_s,
                "vib_s":            vib_s,
                "cur_s":            cur_s,
                "status":           status,
                "buf_len":          len(self._buf),
                "analysis_running": running,
                "uptime":           int(elapsed),
                "stats": {
                    "readings":        self._stats["readings"],
                    "warnings":        self._stats["warnings"],
                    "criticals":       self._stats["criticals"],
                    "analyses":        self._stats["analyses"],
                    "analysis_errors": self._stats["analysis_errors"],
                },
            })

            # ── 분석 트리거 ──────────────────────────────────────────
            if status != "NORMAL":
                with self._lock:
                    if not self._running:
                        cooldown_ok = (now - self._last_at) >= self.cooldown
                        if cooldown_ok:
                            self._running = True
                            self._last_at = now
                            fault_args    = (temp, vib, current, status, list(self._buf))
                            action        = "start"
                        else:
                            action = "cooldown"
                    else:
                        is_first      = self._pending is None
                        self._pending = {
                            "temp": temp, "vib": vib, "current": current,
                            "status": status, "buf": list(self._buf),
                        }
                        action = "queue" if is_first else None

                if action == "start":
                    if status == "CRITICAL":
                        self._stats["criticals"] += 1
                    else:
                        self._stats["warnings"] += 1
                    self._broadcast({"type": "analysis_start", "status": status})
                    threading.Thread(
                        target=self._do_analysis, args=fault_args, daemon=True
                    ).start()
                elif action == "queue":
                    if status == "CRITICAL":
                        self._stats["criticals"] += 1
                    else:
                        self._stats["warnings"] += 1
                    self._broadcast({"type": "analysis_queued", "status": status})

            time.sleep(0.1)

    @property
    def config(self) -> dict:
        return {
            "equipment_id":    self.equipment_id,
            "cooldown":        self.cooldown,
            "sensor_interval": self.sensor_interval,
            "buffer_seconds":  BUFFER_SECONDS,
            "thresholds": {
                "temp":    {"warning": TEMP_WARNING,    "critical": TEMP_CRITICAL},
                "vib":     {"warning": VIB_WARNING,     "critical": VIB_CRITICAL},
                "current": {"warning": CURRENT_WARNING, "critical": CURRENT_CRITICAL},
            },
        }


# ── 진입점 ────────────────────────────────────────────────────────────────
def run_web(
    equipment_ids: list[str] | None       = None,
    equipment_config: str | None          = None,
    log_level: str                        = "WARNING",
    cooldown: int | None                  = None,
    sensor_interval: float | None         = None,
    host: str                             = "127.0.0.1",
    port: int                             = 8000,
) -> None:
    setup_logging(log_level)
    get_repository().init()

    _cooldown  = cooldown        if cooldown        is not None else ANALYSIS_COOLDOWN
    _sensor_iv = sensor_interval if sensor_interval is not None else _SENSOR_INTERVAL

    eq_defs = _load_equipment(equipment_config, equipment_ids)
    cm      = _ConnectionManager()
    cores: dict[str, _MonitoringCore] = {
        eq.id: _MonitoringCore(eq.id, _cooldown, _sensor_iv, cm)
        for eq in eq_defs
    }

    eq_info_list = [
        {
            "id":       eq.id,
            "name":     eq.name or eq.id,
            "type":     eq.type,
            "location": eq.location,
            "config":   cores[eq.id].config,
        }
        for eq in eq_defs
    ]

    app = FastAPI(title="설비 모니터링")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.on_event("startup")
    async def _startup() -> None:
        cm.set_loop(asyncio.get_event_loop())
        for core in cores.values():
            threading.Thread(target=core.sensor_loop, daemon=True).start()

    @app.get("/api/equipment")
    async def _equipment() -> list:
        return eq_info_list

    @app.websocket("/ws")
    async def _ws(websocket: WebSocket) -> None:
        await websocket.accept()
        cm.add(websocket)
        try:
            while True:
                raw = await websocket.receive_text()
                msg = json.loads(raw)
                if msg.get("type") == "interrupt_response":
                    eq_id = str(msg.get("equipment_id", ""))
                    if eq_id in cores:
                        cores[eq_id].approve(bool(msg.get("approved")))
        except WebSocketDisconnect:
            pass
        finally:
            cm.remove(websocket)

    dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
    if dist.exists():
        app.mount("/", StaticFiles(directory=str(dist), html=True), name="static")

    eq_summary = ", ".join(e.id for e in eq_defs)
    print(f"\n{'='*55}")
    print(f"  설비 모니터링 웹 서버")
    print(f"  설비 수     : {len(eq_defs)}대  ({eq_summary})")
    print(f"  주소        : http://{host}:{port}")
    print(f"  쿨다운      : {_cooldown}초")
    print(f"  종료        : Ctrl+C")
    print(f"{'='*55}\n")

    uvicorn.run(app, host=host, port=port, log_level="warning")
