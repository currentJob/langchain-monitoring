"""터미널 기반 무중단 설비 모니터링.

분석 큐 동작
────────────
· 쿨다운이 지난 이상 감지 → 분석 중이 아니면 즉시 실행
· 분석 실행 중에 쿨다운이 지난 이상 재감지 → _pending 에 최신 1건 보관
· 현재 분석 완료 시 _pending 을 꺼내 연속 실행
· _lock 으로 check-and-set 원자화 (간헐적 미동작 방지)
"""

import logging
import threading
import time
from collections import deque
from datetime import datetime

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

_SENSOR_INTERVAL  = 1.0
_DISPLAY_INTERVAL = 0.1


def _render_status_line(
    timestamp: str,
    temp: float, temp_s: str,
    vib: float,  vib_s: str,
    current: float, cur_s: str,
    buf_len: int,
    status: str,
    analysis_running: bool,
) -> None:
    flag = " [분석중]" if analysis_running else "        "
    print(
        f"\r[{timestamp}]  "
        f"TEMP:{temp:6.2f}°C({temp_s[0]})  "
        f"VIB:{vib:5.2f}mm/s({vib_s[0]})  "
        f"CUR:{current:5.2f}A({cur_s[0]})  "
        f"BUF:{buf_len:2d}s  "
        f"[{status}]{flag}",
        end="",
        flush=True,
    )


def run(
    equipment_id: str = "PRESS-01",
    log_level: str = "WARNING",
    cooldown: int | None = None,
    sensor_interval: float | None = None,
) -> None:
    setup_logging(log_level)
    _logger.info("모니터링 시작: equipment_id=%s", equipment_id)

    analysis_cooldown = cooldown        if cooldown        is not None else ANALYSIS_COOLDOWN
    sensor_iv         = sensor_interval if sensor_interval is not None else _SENSOR_INTERVAL

    get_repository().init()
    app = build_graph()

    buffer: deque           = deque(maxlen=BUFFER_SECONDS)
    last_sensor_at: float   = 0.0
    last_reading: tuple[float, float, float] = (60.0, 3.2, 25.0)

    # ── 분석 동시성 제어 ────────────────────────────────────────────
    _lock          = threading.Lock()
    _running       = False               # 분석 실행 중 여부
    _pending: dict | None = None         # 쿨다운 통과 후 대기 중인 이상
    _last_at       = 0.0                 # 마지막 분석 스폰/큐잉 시각

    # Human-in-the-loop 대기 중 상태 표시 일시 정지
    _waiting_input = threading.Event()

    stats = {
        "start_time":      time.time(),
        "readings":        0,
        "warnings":        0,
        "criticals":       0,
        "analyses":        0,
        "analysis_errors": 0,
    }

    def _ask_approval(interrupt_value: dict) -> bool:
        _waiting_input.set()
        try:
            print(f"\n\n{'='*55}")
            print("[인간 승인 필요]")
            print(interrupt_value.get("question", ""))
            answer = input("\n비상 정지를 승인하시겠습니까? (y/n): ").strip().lower()
            print()
            return answer == "y"
        finally:
            _waiting_input.clear()

    def _do_analysis(
        temp: float, vib: float, current: float,
        status: str, buf_snapshot: list,
    ) -> None:
        """분석 전용 스레드. 완료 후 pending 이 있으면 연속 실행한다."""
        nonlocal _running, _pending, _last_at

        _logger.warning(
            "%s: TEMP=%.1f°C VIB=%.2f CUR=%.1fA (분석 시작)",
            status, temp, vib, current,
        )
        try:
            result = run_analysis(
                app, equipment_id,
                temp, vib, current, buf_snapshot,
                on_interrupt=_ask_approval,
            )
            stats["analyses"] += 1
            _logger.info("분석 완료: %s", equipment_id)

            if result and "report" in result:
                if not _waiting_input.is_set():
                    print()
                print(result["report"])

        except Exception as exc:
            stats["analysis_errors"] += 1
            _logger.error("분석 오류: %s", exc, exc_info=True)
            if not _waiting_input.is_set():
                print()
            print(f"  [ERROR] 분석 실패 — 모니터링 계속: {exc}")

        finally:
            # ── 큐 대기 처리 ─────────────────────────────────────
            with _lock:
                next_fault = _pending
                _pending   = None
                if next_fault is not None:
                    _running = True          # 연속 분석 유지
                    # _last_at 은 체인 완료 시 갱신 (아직 아님)
                else:
                    _running = False
                    _last_at = time.time()   # 체인 완료 → 쿨다운 재시작

            if next_fault is not None:
                _logger.warning(
                    "대기 분석 시작: %s TEMP=%.1f°C VIB=%.2f CUR=%.1fA",
                    next_fault["status"], next_fault["temp"],
                    next_fault["vib"],    next_fault["current"],
                )
                if not _waiting_input.is_set():
                    print()
                print(
                    f"\n{'!'*55}\n"
                    f"  [{next_fault['status']}] 대기 분석 시작\n"
                    f"{'!'*55}"
                )
                threading.Thread(
                    target=_do_analysis,
                    args=(
                        next_fault["temp"], next_fault["vib"],
                        next_fault["current"], next_fault["status"],
                        next_fault["buf"],
                    ),
                    daemon=True,
                ).start()

    print("=" * 55)
    print(f"  설비 모니터링 시작 : {equipment_id}")
    print(f"  센서 수집 주기     : {sensor_iv}초")
    print(f"  추세 버퍼         : {BUFFER_SECONDS}초")
    print(f"  분석 쿨다운       : {analysis_cooldown}초")
    print(f"  로그 파일         : logs/monitor.log")
    print(f"  종료              : Ctrl+C")
    print("=" * 55)

    try:
        while True:
            now = time.time()

            # ── 센서 수집 ─────────────────────────────────────────
            if now - last_sensor_at >= sensor_iv:
                temp, vib, current = next_reading()
                buffer.append({"temperature": temp, "vibration": vib, "current": current})
                last_sensor_at = now
                last_reading   = (temp, vib, current)
                stats["readings"] += 1
            else:
                temp, vib, current = last_reading

            temp_s = evaluate_sensor(temp,    TEMP_WARNING,    TEMP_CRITICAL)
            vib_s  = evaluate_sensor(vib,     VIB_WARNING,     VIB_CRITICAL)
            cur_s  = evaluate_sensor(current, CURRENT_WARNING, CURRENT_CRITICAL)
            status = overall_status(temp_s, vib_s, cur_s)

            # ── 상태 표시 ─────────────────────────────────────────
            if not _waiting_input.is_set():
                _render_status_line(
                    datetime.now().strftime("%H:%M:%S"),
                    temp, temp_s, vib, vib_s, current, cur_s,
                    len(buffer), status,
                    analysis_running=_running,
                )

            # ── 분석 트리거 ──────────────────────────────────────
            if status != "NORMAL":
                with _lock:
                    if not _running:
                        # 분석 중이 아닐 때만 쿨다운 확인
                        cooldown_ok = (now - _last_at) >= analysis_cooldown
                        if cooldown_ok:
                            _running = True
                            _last_at = now
                            fault_args = (temp, vib, current, status, list(buffer))
                            action = "start"
                        else:
                            fault_args = None
                            action = "cooldown"
                    else:
                        # 분석 중: 쿨다운 무관하게 최신 이상을 pending 에 저장
                        # _last_at 갱신 금지 (슬라이딩 쿨다운 버그 방지)
                        is_first_queue = _pending is None
                        _pending = {
                            "temp": temp, "vib": vib, "current": current,
                            "status": status, "buf": list(buffer),
                        }
                        fault_args = None
                        action = "queue" if is_first_queue else None

                if action == "start":
                    if status == "CRITICAL":
                        stats["criticals"] += 1
                    else:
                        stats["warnings"] += 1
                    print()
                    print(
                        f"\n{'!'*55}\n"
                        f"  [{status}] 감지 — 분석 시작 (모니터링 계속)\n"
                        f"{'!'*55}"
                    )
                    _logger.warning("%s 감지 — 분석 스폰", status)
                    threading.Thread(
                        target=_do_analysis,
                        args=fault_args,
                        daemon=True,
                    ).start()
                elif action == "queue":
                    if status == "CRITICAL":
                        stats["criticals"] += 1
                    else:
                        stats["warnings"] += 1
                    _logger.warning("%s 감지 — 분석 대기 큐 등록", status)
                    print()
                    print(f"  [{status}] 이상 감지 — 현재 분석 완료 후 실행 예정")

            time.sleep(_DISPLAY_INTERVAL)

    except KeyboardInterrupt:
        elapsed = time.time() - stats["start_time"]
        hh = int(elapsed // 3600)
        mm = int(elapsed % 3600 // 60)
        ss = int(elapsed % 60)

        print(f"\n\n{'='*55}")
        print(f"  모니터링 종료 : {equipment_id}")
        print(f"  가동 시간     : {hh:02d}:{mm:02d}:{ss:02d}")
        print(f"  총 센서 수집  : {stats['readings']:,}회")
        print(f"  WARNING 횟수  : {stats['warnings']:,}회")
        print(f"  CRITICAL 횟수 : {stats['criticals']:,}회")
        print(f"  LLM 분석 횟수 : {stats['analyses']:,}회")
        if stats["analysis_errors"]:
            print(f"  분석 오류     : {stats['analysis_errors']:,}회")
        print(f"{'='*55}")

        _logger.info(
            "종료: 가동 %02d:%02d:%02d, 수집 %d회, W %d, C %d, 분석 %d회",
            hh, mm, ss,
            stats["readings"], stats["warnings"],
            stats["criticals"], stats["analyses"],
        )
