"""FastAPI + WebSocket 기반 실시간 웹 모니터링 서버 (다중 설비 지원)."""

import asyncio
import json
import logging
import re
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Set

import uvicorn
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openai import AsyncOpenAI

from monitoring.application.graph import build_graph
from monitoring.application.pipeline import run_analysis
from monitoring.domain.sensor import evaluate_sensor, overall_status
from monitoring.infrastructure.log import setup_logging
from monitoring.infrastructure.repository import get_repository
from monitoring.interface.stream import next_reading
from monitoring.settings import (
    ANALYSIS_COOLDOWN,
    BUFFER_SECONDS,
    CODE_CHAT_MAX_CONTINUATIONS,
    CURRENT_CRITICAL,
    CURRENT_WARNING,
    LLM_API_KEY,
    LLM_BASE_URL,
    LLM_CODE_CONTEXT_CHARS,
    LLM_EDIT_CONTEXT_CHARS,
    LLM_EDIT_MAX_TOKENS,
    LLM_MAX_TOKENS,
    LLM_MODEL,
    TEMP_CRITICAL,
    TEMP_WARNING,
    VIB_CRITICAL,
    VIB_WARNING,
)

_logger = logging.getLogger(__name__)
_SENSOR_INTERVAL = 1.0

# ── 코드 컨텍스트 빌더 ────────────────────────────────────────────────────
_EXCLUDE_DIRS = {'.venv', 'node_modules', 'dist', '__pycache__', '.git', '.claude', '_workspace'}

# 전체 내용을 포함할 핵심 파일 (경로는 프로젝트 루트 기준 / 구분자)
_CORE_FILES = {
    'main.py',
    'monitoring/settings.py',
    'monitoring/domain/state.py',
    'monitoring/domain/sensor.py',
    'monitoring/application/graph.py',
    'monitoring/application/pipeline.py',
    'monitoring/application/nodes/analysis.py',
    'monitoring/application/nodes/intelligence.py',
    'monitoring/application/nodes/actions.py',
    'monitoring/application/nodes/persistence.py',
    'monitoring/application/nodes/retrieval.py',
    'monitoring/infrastructure/llm.py',
    'monitoring/infrastructure/repository.py',
    'monitoring/interface/web_server.py',
    'monitoring/interface/stream.py',
    'frontend/src/App.tsx',
    'frontend/src/types.ts',
}
_MAX_CORE_CHARS  = 8_000   # 핵심 파일 최대 길이
_MAX_OTHER_LINES = 30      # 비핵심 파일: 상위 N줄만 포함
_EDITABLE_SUFFIXES = {'.py', '.ts', '.tsx', '.js', '.jsx', '.css', '.html', '.json', '.md', '.toml'}
_EDIT_DENY_NAMES = {'uv.lock', 'events.db'}


def _build_code_context(project_root: Path, limit_chars: int = LLM_CODE_CONTEXT_CHARS) -> tuple[str, list[str]]:
    """핵심 파일은 전체, 나머지는 상위 30줄만 포함해 컨텍스트 반환."""
    parts: list[str] = []
    files: list[str] = []

    for path in sorted(project_root.rglob('*')):
        if not path.is_file():
            continue
        if path.suffix not in {'.py', '.ts', '.tsx'}:
            continue
        if any(ex in path.parts for ex in _EXCLUDE_DIRS):
            continue
        if path.name == '__init__.py':
            continue

        rel = str(path.relative_to(project_root)).replace('\\', '/')
        lang = 'python' if path.suffix == '.py' else 'typescript'

        try:
            text = path.read_text(encoding='utf-8', errors='replace')
        except Exception:
            continue

        if rel in _CORE_FILES:
            content = text[:_MAX_CORE_CHARS]
            if len(text) > _MAX_CORE_CHARS:
                content += '\n# ... (truncated)'
        else:
            lines = text.splitlines()
            content = '\n'.join(lines[:_MAX_OTHER_LINES])
            if len(lines) > _MAX_OTHER_LINES:
                content += f'\n# ... ({len(lines) - _MAX_OTHER_LINES} lines omitted)'

        block = f"### {rel}\n```{lang}\n{content}\n```"
        used_chars = sum(len(part) for part in parts)
        remaining_chars = limit_chars - used_chars
        if remaining_chars <= 0:
            break
        if len(block) > remaining_chars:
            block = block[:remaining_chars] + "\n# ... (context budget reached)\n```"

        parts.append(block)
        files.append(rel)

    return '\n\n'.join(parts), files


def _safe_project_file(project_root: Path, rel_path: str) -> Path:
    rel_path = rel_path.replace('\\', '/').lstrip('/')
    if not rel_path or rel_path.startswith('../') or '/..' in rel_path:
        raise ValueError(f"invalid path: {rel_path}")

    root = project_root.resolve()
    path = (root / rel_path).resolve()
    if root not in path.parents and path != root:
        raise ValueError(f"path escapes project root: {rel_path}")
    if any(part in _EXCLUDE_DIRS for part in path.relative_to(root).parts):
        raise ValueError(f"path is not editable: {rel_path}")
    if path.name in _EDIT_DENY_NAMES:
        raise ValueError(f"path is protected: {rel_path}")
    if path.suffix not in _EDITABLE_SUFFIXES:
        raise ValueError(f"unsupported file type: {rel_path}")
    return path


def _parse_json_object(text: str) -> dict[str, Any]:
    import ast
    decoder = json.JSONDecoder()
    cleaned = text.strip()

    # Qwen3 등 reasoning 모델이 <think>…</think> 블록을 앞에 붙이는 경우 제거
    cleaned = re.sub(r'<think>[\s\S]*?</think>', '', cleaned, flags=re.DOTALL).strip()

    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()

    # 시도 1: 표준 JSON 파싱
    _first_err: Exception | None = None
    try:
        return _ensure_dict(json.loads(cleaned))
    except json.JSONDecodeError as e:
        _first_err = e  # except 블록 밖에서도 참조할 수 있도록 별도 변수에 저장

    # {…} 범위 추출
    start = cleaned.find("{")
    end   = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError(f"JSON 객체를 찾을 수 없습니다: {_first_err}")
    candidate = cleaned[start:end + 1]

    # 시도 2: 추출된 후보만으로 파싱
    try:
        return _ensure_dict(decoder.raw_decode(candidate)[0])
    except json.JSONDecodeError:
        pass

    # 시도 3: trailing comma만 제거 (문자열 내부를 건드리지 않으므로 안전)
    safe = re.sub(r',\s*([}\]])', r'\1', candidate)
    try:
        return _ensure_dict(decoder.raw_decode(safe)[0])
    except json.JSONDecodeError:
        pass

    # 시도 4: Python dict 리터럴 (단순한 단일 따옴표 JSON)
    try:
        return _ensure_dict(ast.literal_eval(candidate))
    except Exception:
        pass

    # 시도 5: 키가 따옴표 없는 경우만 (원래 오류가 "property name" 관련일 때만 적용)
    # 이 정규식은 문자열 값 내부의 코드 패턴도 오염시킬 수 있으므로 최후 수단
    if "property name" in str(_first_err):
        risky = re.sub(r'([{,]\s*)([A-Za-z_][A-Za-z0-9_]*)\s*:', r'\1"\2":', safe)
        try:
            return _ensure_dict(decoder.raw_decode(risky)[0])
        except json.JSONDecodeError:
            pass

    raise ValueError(f"LLM JSON 파싱 실패: {_first_err}")


def _ensure_dict(obj: Any) -> dict[str, Any]:
    if not isinstance(obj, dict):
        raise ValueError("LLM response must be a JSON object")
    return obj


async def _llm_edit(
    client: "AsyncOpenAI",
    messages: list[dict],
) -> str:
    """JSON 편집 요청을 LLM에 보내고, 잘린 경우 최대 3회 이어받아 전체 텍스트 반환."""
    raw = ""
    req = messages
    for attempt in range(4):
        completion = await client.chat.completions.create(
            model=LLM_MODEL,
            messages=req,
            stream=False,
            max_tokens=LLM_EDIT_MAX_TOKENS,
            temperature=0.1,
        )
        chunk = completion.choices[0].message.content or ""
        raw += chunk
        if completion.choices[0].finish_reason != "length":
            break
        if attempt < 3:
            req = [
                messages[0],
                {"role": "assistant", "content": raw},
                {
                    "role": "user",
                    "content": (
                        "The previous JSON response was cut off by the token limit. "
                        "Continue exactly from where you stopped — output only the remaining "
                        "JSON text, no preamble, no repetition."
                    ),
                },
            ]
    return raw


def _validate_python_syntax(changes: list[dict[str, Any]]) -> list[str]:
    """변경 목록에서 Python 파일만 문법 검사. 오류 메시지 목록 반환."""
    import py_compile
    import tempfile
    errors: list[str] = []
    for change in changes:
        path = change.get("path", "")
        content = change.get("content", "")
        if not (isinstance(path, str) and path.endswith(".py") and content):
            continue
        with tempfile.NamedTemporaryFile(
            suffix=".py", delete=False, mode="w", encoding="utf-8"
        ) as f:
            f.write(content)
            tmp = f.name
        try:
            py_compile.compile(tmp, doraise=True)
        except py_compile.PyCompileError as e:
            errors.append(f"[{path}] {str(e).replace(tmp, path)}")
        finally:
            try:
                import os as _os
                _os.unlink(tmp)
            except OSError:
                pass
    return errors


def _apply_code_changes(project_root: Path, changes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    applied: list[dict[str, Any]] = []
    for change in changes:
        rel_path = str(change.get("path", "")).strip()
        content = change.get("content")
        if not rel_path or not isinstance(content, str):
            raise ValueError("each file change must include path and content")

        path = _safe_project_file(project_root, rel_path)
        old_content = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
        if old_content == content:
            applied.append({"path": rel_path, "changed": False})
            continue

        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="")
        applied.append({"path": rel_path, "changed": True})
    return applied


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

    @app.post("/api/chat")
    async def _chat(request: Request) -> StreamingResponse:
        body    = await request.json()
        history = body.get("messages", [])
        system  = {
            "role":    "system",
            "content": (
                "당신은 공장 설비 모니터링 AI 어시스턴트입니다. "
                "설비 운영, 이상 감지, 유지보수에 관한 질문에 답변하세요. "
                "<think> 태그를 절대 출력하지 마세요."
            ),
        }
        messages = [system] + history

        async def generate():
            client = AsyncOpenAI(base_url=LLM_BASE_URL, api_key=LLM_API_KEY)
            # <think>…</think> 스트리밍 필터 상태
            buf      = ""
            in_think = False
            try:
                stream = await client.chat.completions.create(
                    model=LLM_MODEL, messages=messages, stream=True,
                )
                async for chunk in stream:
                    delta = chunk.choices[0].delta.content or ""
                    if not delta:
                        continue
                    buf += delta
                    output = ""
                    while buf:
                        if in_think:
                            end = buf.find("</think>")
                            if end == -1:
                                buf = ""
                                break
                            in_think = False
                            buf = buf[end + 8:]
                        else:
                            start = buf.find("<think>")
                            if start == -1:
                                output += buf
                                buf = ""
                                break
                            output  += buf[:start]
                            in_think = True
                            buf      = buf[start + 7:]
                    if output:
                        yield f"data: {json.dumps({'chunk': output}, ensure_ascii=False)}\n\n"
            except Exception as exc:
                yield f"data: {json.dumps({'error': str(exc)})}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(
            generate(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    _project_root = Path(__file__).resolve().parent.parent.parent

    @app.get("/api/code-files")
    async def _code_files() -> dict:
        _, files = _build_code_context(_project_root)
        return {"files": files, "count": len(files)}

    @app.post("/api/code-chat")
    async def _code_chat(request: Request) -> StreamingResponse:
        body    = await request.json()
        history = body.get("messages", [])

        code_context, files = _build_code_context(_project_root)
        system = {
            "role": "system",
            "content": (
                "당신은 이 프로젝트(langchain-monitoring)의 소스코드를 완전히 이해하는 "
                "AI 코드 리뷰어이자 개선 어시스턴트입니다.\n"
                "<think> 태그를 절대 출력하지 마세요.\n\n"
                "## 프로젝트 개요\n"
                "- 공장 설비 실시간 모니터링 시스템\n"
                "- Backend: Python / LangGraph / FastAPI / SQLite\n"
                "- Frontend: React / TypeScript / Vite / Tailwind / Recharts\n"
                "- LLM: Qwen3-14B-FP8 (OpenAI 호환 로컬 서버)\n\n"
                f"## 소스코드 ({len(files)}개 파일)\n\n"
                f"{code_context}\n\n"
                "## 역할\n"
                "1. **버그 발견** — 논리 오류, 예외 처리 누락, 타입 불일치\n"
                "2. **코드 개선** — 리팩토링, 성능, 가독성\n"
                "3. **아키텍처 분석** — 레이어 위반, 의존성 문제\n"
                "4. **기능 제안** — 누락된 기능, 개선 방향\n\n"
                "코드 변경 제안 시 반드시 변경 전/후 코드를 구체적으로 보여주세요."
            ),
        }
        messages = [system] + history

        async def generate():
            client   = AsyncOpenAI(base_url=LLM_BASE_URL, api_key=LLM_API_KEY)
            buf      = ""
            in_think = False
            try:
                visible_parts: list[str] = []
                request_messages = messages

                for attempt in range(CODE_CHAT_MAX_CONTINUATIONS + 1):
                    finish_reason = None
                    stream = await client.chat.completions.create(
                        model=LLM_MODEL,
                        messages=request_messages,
                        stream=True,
                        max_tokens=LLM_MAX_TOKENS,
                    )

                    async for chunk in stream:
                        if not chunk.choices:
                            continue

                        choice = chunk.choices[0]
                        finish_reason = choice.finish_reason or finish_reason
                        delta = choice.delta.content or ""
                        if not delta:
                            continue

                        buf += delta
                        output = ""
                        while buf:
                            if in_think:
                                end = buf.find("</think>")
                                if end == -1:
                                    buf = ""
                                    break
                                in_think = False
                                buf = buf[end + 8:]
                            else:
                                start = buf.find("<think>")
                                if start == -1:
                                    output += buf
                                    buf = ""
                                    break
                                output  += buf[:start]
                                in_think = True
                                buf      = buf[start + 7:]
                        if output:
                            visible_parts.append(output)
                            yield f"data: {json.dumps({'chunk': output}, ensure_ascii=False)}\n\n"

                    if finish_reason != "length" or attempt >= CODE_CHAT_MAX_CONTINUATIONS:
                        break

                    request_messages = [
                        {
                            "role": "system",
                            "content": (
                                "당신은 코드 리뷰 답변을 이어 작성하는 어시스턴트입니다. "
                                "이미 작성한 내용을 반복하지 말고 끊긴 지점 다음부터 자연스럽게 완성하세요. "
                                "<think> 태그를 절대 출력하지 마세요."
                            ),
                        },
                        {"role": "assistant", "content": "".join(visible_parts)},
                        {
                            "role": "user",
                            "content": (
                                "이전 답변이 출력 길이 제한으로 중간에 끊겼습니다. "
                                "이미 작성한 내용은 반복하지 말고 바로 다음 문장부터 이어서 완성해 주세요."
                            ),
                        },
                    ]
            except Exception as exc:
                yield f"data: {json.dumps({'error': str(exc)})}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(
            generate(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.post("/api/code-apply")
    async def _code_apply(request: Request) -> JSONResponse:
        body = await request.json()
        instruction = str(body.get("instruction", "")).strip()
        if not instruction:
            raise HTTPException(status_code=400, detail="instruction is required")

        code_context, files = _build_code_context(_project_root, LLM_EDIT_CONTEXT_CHARS)
        user = {
            "role": "user",
            "content": (
                f"User request:\n{instruction}\n\n"
                f"Editable source context ({len(files)} files, truncated if needed):\n\n{code_context}"
            ),
        }

        try:
            client = AsyncOpenAI(base_url=LLM_BASE_URL, api_key=LLM_API_KEY)

            edit_system = {
                "role": "system",
                "content": (
                    "You are an automated code editor for this local project. "
                    "Return only a valid JSON object. Do not use markdown fences. "
                    "The JSON schema is: "
                    '{"summary":"short Korean summary","files":[{"path":"relative/path","content":"full new file content"}]}. '
                    "Only include files that must be changed. "
                    "Use existing project style. Preserve unrelated code. "
                    "Do not modify lock files, databases, generated reports, node_modules, dist, .git, or .venv. "
                    "Every content value must be the complete replacement content for that file."
                ),
            }

            # ── 자동 디버그 루프 (최대 3라운드) ──────────────────────────
            # 1) LLM이 코드 생성 → 2) Python 문법 검사 → 오류 있으면 피드백 → 반복
            req_messages: list[dict] = [edit_system, user]
            parsed: dict = {}
            changes: list = []
            debug_rounds: list[str] = []

            for debug_round in range(4):
                raw = await _llm_edit(client, req_messages)
                parsed = _parse_json_object(raw)
                changes = parsed.get("files", [])
                if not isinstance(changes, list):
                    raise ValueError("files must be a list")
                if len(changes) > 8:
                    raise ValueError("too many files requested in one edit")

                syntax_errors = _validate_python_syntax(changes)
                if not syntax_errors:
                    break  # 오류 없음 → 적용으로 진행

                if debug_round >= 3:
                    _logger.warning("code apply: max debug rounds reached, applying anyway")
                    break

                # 오류를 LLM에 피드백해서 자동 수정 요청
                err_text = "\n".join(syntax_errors)
                debug_rounds.append(f"round {debug_round + 1}: {len(syntax_errors)} error(s)")
                _logger.warning("code apply debug %d: %s", debug_round + 1, err_text)
                req_messages = [
                    edit_system,
                    {"role": "assistant", "content": raw},
                    {
                        "role": "user",
                        "content": (
                            "The generated Python code has syntax errors. "
                            "Fix all errors and return the complete corrected JSON "
                            "(same schema as before, full file contents).\n\n"
                            f"Errors:\n{err_text}"
                        ),
                    },
                ]

            applied = _apply_code_changes(_project_root, changes)
            summary = str(parsed.get("summary", "변경을 적용했습니다."))
            if debug_rounds:
                summary += f" (자동 디버그 {len(debug_rounds)}회 수행)"
            return JSONResponse({"summary": summary, "applied": applied})
        except HTTPException:
            raise
        except Exception as exc:
            _logger.error("code apply failed: %s", exc, exc_info=True)
            return JSONResponse(
                {"error": str(exc)},
                status_code=500,
            )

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
