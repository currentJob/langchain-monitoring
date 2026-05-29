"""Tkinter + matplotlib 기반 설비 모니터링 대시보드."""

from __future__ import annotations

import logging
import queue
import threading
import time
from collections import deque
from datetime import datetime
from tkinter import messagebox
import tkinter as tk

import matplotlib
matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

from monitoring.application.graph import build_graph
from monitoring.application.pipeline import run_analysis
from monitoring.domain.sensor import evaluate_sensor, overall_status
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

# ── 색상 팔레트 (Catppuccin Mocha 계열) ──────────────────────────────
_BG    = "#1e1e2e"
_PANEL = "#2a2a3e"
_FG    = "#cdd6f4"

_STATUS_FG = {
    "NORMAL":   "#a6e3a1",
    "WARNING":  "#f9e2af",
    "CRITICAL": "#f38ba8",
}
_STATUS_BG = {
    "NORMAL":   "#1a3028",
    "WARNING":  "#3a2e00",
    "CRITICAL": "#3a0010",
}

_CHART_LINE = "#89b4fa"
_WARN_LINE  = "#f9e2af"
_CRIT_LINE  = "#f38ba8"


class MonitorApp(tk.Tk):
    """모니터링 대시보드 메인 윈도우.

    스레드 구조
    ───────────
    메인 스레드  : Tkinter mainloop + 100ms 폴링으로 UI 갱신
    센서 스레드  : 센서 수집 전용, 항상 실행 (무중단)
    분석 스레드  : 이상 감지 시 별도 스폰, 완료 후 소멸

    분석 큐 동작
    ────────────
    · 쿨다운이 지난 이상 감지 → 분석 중이 아니면 즉시 실행
    · 분석 실행 중에 쿨다운이 지난 이상 재감지 → pending_fault에 최신 1건 보관
    · 현재 분석 완료 시 pending_fault 를 꺼내 연속 실행
    · _analysis_lock 으로 check-and-set 을 원자화 (간헐적 미동작 방지)
    """

    def __init__(
        self,
        equipment_id: str = "PRESS-01",
        cooldown: int | None = None,
        sensor_interval: float | None = None,
    ) -> None:
        super().__init__()
        self._equipment_id = equipment_id
        self._cooldown     = cooldown        if cooldown        is not None else ANALYSIS_COOLDOWN
        self._sensor_iv    = sensor_interval if sensor_interval is not None else 1.0

        # ── 스레드 간 통신 ──────────────────────────────────────────
        self._queue: queue.Queue              = queue.Queue()
        self._interrupt_event                 = threading.Event()
        self._interrupt_response: bool | None = None

        # ── 분석 동시성 제어 ────────────────────────────────────────
        # Lock 으로 check-and-set 을 원자화 → 간헐적 미동작 방지
        self._analysis_lock                   = threading.Lock()
        self._analysis_running                = False
        self._pending_fault: dict | None      = None   # 쿨다운 통과 후 대기 중인 이상

        # 쿨다운 기준 시각 (분석 스폰 또는 큐잉 시각으로 갱신)
        self._last_analysis_at: float = 0.0

        # ── 데이터 ──────────────────────────────────────────────────
        # 센서 버퍼 (센서 스레드가 씀, 분석 스레드는 스냅샷만 읽음)
        self._buf: deque = deque(maxlen=BUFFER_SECONDS)

        # 차트용 히스토리 (메인 스레드에서만 접근)
        self._temp_hist:    deque = deque(maxlen=BUFFER_SECONDS)
        self._vib_hist:     deque = deque(maxlen=BUFFER_SECONDS)
        self._current_hist: deque = deque(maxlen=BUFFER_SECONDS)

        self._stats = {
            "start_time": time.time(),
            "readings": 0, "warnings": 0, "criticals": 0, "analyses": 0,
        }

        self.title(f"설비 모니터링  —  {equipment_id}")
        self.configure(bg=_BG)
        self.minsize(1100, 720)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self._build_ui()
        self._start_worker()
        self._poll()

    # ── UI 구성 ──────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=0)
        self.rowconfigure(1, weight=0)
        self.rowconfigure(2, weight=3)
        self.rowconfigure(3, weight=1, minsize=160)

        self._build_header()
        self._build_status_cards()
        self._build_charts()
        self._build_log()

    def _build_header(self) -> None:
        f = tk.Frame(self, bg=_PANEL, pady=7)
        f.grid(row=0, column=0, sticky="ew")
        f.columnconfigure(1, weight=1)

        tk.Label(
            f,
            text=f"  설비 모니터링 : {self._equipment_id}",
            font=("Consolas", 13, "bold"),
            bg=_PANEL, fg=_FG,
        ).grid(row=0, column=0, sticky="w", padx=14)

        self._lbl_uptime = tk.Label(
            f, text="가동: 00:00:00",
            font=("Consolas", 9), bg=_PANEL, fg="#555",
        )
        self._lbl_uptime.grid(row=0, column=2, sticky="e", padx=14)

    def _build_status_cards(self) -> None:
        f = tk.Frame(self, bg=_BG)
        f.grid(row=1, column=0, sticky="ew", padx=10, pady=8)
        for i in range(4):
            f.columnconfigure(i, weight=1)

        sensors = [
            ("온  도", "°C",   "temp", TEMP_WARNING,    TEMP_CRITICAL),
            ("진  동", "mm/s", "vib",  VIB_WARNING,     VIB_CRITICAL),
            ("전  류", "A",    "cur",  CURRENT_WARNING, CURRENT_CRITICAL),
        ]
        self._sensor_labels: dict = {}

        for col, (name, unit, key, warn, crit) in enumerate(sensors):
            card = tk.Frame(f, bg=_PANEL, padx=14, pady=10)
            card.grid(row=0, column=col, sticky="ew", padx=5)

            tk.Label(card, text=name, font=("Consolas", 9),
                     bg=_PANEL, fg="#666").pack(anchor="w")

            val_lbl = tk.Label(
                card, text="--",
                font=("Consolas", 26, "bold"), bg=_PANEL, fg=_FG,
            )
            val_lbl.pack(anchor="w")

            tk.Label(card, text=unit, font=("Consolas", 8),
                     bg=_PANEL, fg="#444").pack(anchor="w")

            stat_lbl = tk.Label(
                card, text="NORMAL",
                font=("Consolas", 10, "bold"),
                bg=_PANEL, fg=_STATUS_FG["NORMAL"],
            )
            stat_lbl.pack(anchor="w", pady=(4, 0))

            tk.Label(
                card,
                text=f"W > {warn}   C > {crit}",
                font=("Consolas", 7), bg=_PANEL, fg="#3a3a5e",
            ).pack(anchor="w")

            self._sensor_labels[key] = {"val": val_lbl, "stat": stat_lbl}

        # 전체 상태 카드
        self._overall_card = tk.Frame(f, bg=_STATUS_BG["NORMAL"], padx=14, pady=10)
        self._overall_card.grid(row=0, column=3, sticky="nsew", padx=5)

        self._lbl_overall_hdr = tk.Label(
            self._overall_card, text="전체 상태",
            font=("Consolas", 9), bg=_STATUS_BG["NORMAL"], fg="#666",
        )
        self._lbl_overall_hdr.pack(anchor="w")

        self._lbl_overall = tk.Label(
            self._overall_card, text="NORMAL",
            font=("Consolas", 22, "bold"),
            bg=_STATUS_BG["NORMAL"], fg=_STATUS_FG["NORMAL"],
        )
        self._lbl_overall.pack(expand=True, pady=4)

    def _build_charts(self) -> None:
        f = tk.Frame(self, bg=_BG)
        f.grid(row=2, column=0, sticky="nsew", padx=10, pady=(0, 4))
        f.columnconfigure(0, weight=1)
        f.rowconfigure(0, weight=1)

        self._fig = Figure(facecolor=_BG)
        self._fig.subplots_adjust(
            left=0.06, right=0.98, top=0.87, bottom=0.13, wspace=0.32,
        )

        specs = [
            ("온도 (°C)",   TEMP_WARNING,    TEMP_CRITICAL),
            ("진동 (mm/s)", VIB_WARNING,     VIB_CRITICAL),
            ("전류 (A)",    CURRENT_WARNING, CURRENT_CRITICAL),
        ]
        axes = self._fig.subplots(1, 3)
        self._chart_axes:  list = []
        self._chart_lines: list = []

        for ax, (title, warn_v, crit_v) in zip(axes, specs):
            ax.set_facecolor(_BG)
            ax.set_title(title, color=_FG, fontsize=9, pad=4)
            ax.tick_params(colors="#555", labelsize=7)
            for sp in ax.spines.values():
                sp.set_color("#333")

            ax.axhline(
                warn_v, color=_WARN_LINE, linewidth=0.9, linestyle="--", alpha=0.65,
                label=f"W:{warn_v}",
            )
            ax.axhline(
                crit_v, color=_CRIT_LINE, linewidth=0.9, linestyle="--", alpha=0.65,
                label=f"C:{crit_v}",
            )
            ax.legend(
                fontsize=6.5, loc="upper right",
                labelcolor=_FG, framealpha=0.15, facecolor=_PANEL,
            )

            (line,) = ax.plot([], [], color=_CHART_LINE, linewidth=1.4)
            self._chart_axes.append(ax)
            self._chart_lines.append(line)

        self._canvas = FigureCanvasTkAgg(self._fig, master=f)
        self._canvas.get_tk_widget().pack(fill="both", expand=True)

    def _build_log(self) -> None:
        f = tk.Frame(self, bg=_BG)
        f.grid(row=3, column=0, sticky="nsew", padx=10, pady=(0, 8))
        f.columnconfigure(0, weight=1)
        f.rowconfigure(1, weight=1)

        tk.Label(
            f, text="  이벤트 로그",
            font=("Consolas", 8, "bold"), bg=_BG, fg="#444",
        ).grid(row=0, column=0, sticky="w", pady=(2, 1))

        self._log_text = tk.Text(
            f, font=("Consolas", 9),
            bg=_PANEL, fg=_FG,
            relief="flat", wrap="word",
            state="disabled",
        )
        self._log_text.grid(row=1, column=0, sticky="nsew")

        sb = tk.Scrollbar(f, command=self._log_text.yview, bg=_BG, troughcolor=_BG)
        sb.grid(row=1, column=1, sticky="ns")
        self._log_text["yscrollcommand"] = sb.set

        self._log_text.tag_config("WARNING",  foreground=_STATUS_FG["WARNING"])
        self._log_text.tag_config("CRITICAL", foreground=_STATUS_FG["CRITICAL"])
        self._log_text.tag_config("ERROR",    foreground="#f38ba8")
        self._log_text.tag_config("INFO",     foreground="#a6e3a1")
        self._log_text.tag_config("NORMAL",   foreground="#555")

    # ── 워커 초기화 ──────────────────────────────────────────────────

    def _start_worker(self) -> None:
        get_repository().init()
        self._app = build_graph()
        threading.Thread(target=self._sensor_loop, daemon=True).start()

    # ── 센서 수집 스레드 (무중단) ─────────────────────────────────────

    def _sensor_loop(self) -> None:
        """센서를 주기적으로 수집한다. 분석 실행 여부와 무관하게 항상 실행."""
        while True:
            temp, vib, current = next_reading()
            self._buf.append({
                "temperature": temp,
                "vibration":   vib,
                "current":     current,
            })

            temp_s = evaluate_sensor(temp,    TEMP_WARNING,    TEMP_CRITICAL)
            vib_s  = evaluate_sensor(vib,     VIB_WARNING,     VIB_CRITICAL)
            cur_s  = evaluate_sensor(current, CURRENT_WARNING, CURRENT_CRITICAL)
            status = overall_status(temp_s, vib_s, cur_s)

            self._queue.put({
                "type":   "reading",
                "temp":   temp,    "temp_s": temp_s,
                "vib":    vib,     "vib_s":  vib_s,
                "cur":    current, "cur_s":  cur_s,
                "status": status,
            })

            if status != "NORMAL":
                now = time.time()

                # ── Lock 으로 check-and-set 원자화 ──────────────────
                with self._analysis_lock:
                    if not self._analysis_running:
                        # 분석 중이 아닐 때만 쿨다운 확인
                        cooldown_ok = (now - self._last_analysis_at) >= self._cooldown
                        if cooldown_ok:
                            self._analysis_running = True
                            self._last_analysis_at = now
                            fault_args = (temp, vib, current, status, list(self._buf))
                            action = "start"
                        else:
                            fault_args = None
                            action = "cooldown"
                    else:
                        # 분석 중: 쿨다운 무관하게 최신 이상을 pending 에 저장
                        # _last_analysis_at 갱신 금지 (슬라이딩 쿨다운 버그 방지)
                        is_first_queue = self._pending_fault is None
                        self._pending_fault = {
                            "temp": temp, "vib": vib, "current": current,
                            "status": status, "buf": list(self._buf),
                        }
                        fault_args = None
                        action = "queue" if is_first_queue else None

                if action == "start":
                    self._queue.put({"type": "analysis_start", "status": status})
                    threading.Thread(
                        target=self._run_analysis,
                        args=fault_args,
                        daemon=True,
                    ).start()
                elif action == "queue":
                    self._queue.put({"type": "analysis_queued", "status": status})

            time.sleep(self._sensor_iv)

    # ── 분석 스레드 ──────────────────────────────────────────────────

    def _run_analysis(
        self,
        temp: float,
        vib: float,
        current: float,
        status: str,
        buf_snapshot: list,
    ) -> None:
        """LLM 분석 + PDF를 비동기 실행.
        완료 후 pending_fault 가 있으면 즉시 연속 실행한다.
        """
        _logger.warning(
            "%s: TEMP=%.1f°C VIB=%.2f CUR=%.1fA (분석 시작)",
            status, temp, vib, current,
        )
        try:
            result = run_analysis(
                self._app, self._equipment_id,
                temp, vib, current, buf_snapshot,
                on_interrupt=self._request_approval,
            )
            self._queue.put({
                "type":   "analysis_done",
                "result": result,
                "status": status,
            })
            _logger.info("분석 완료: %s", self._equipment_id)
        except Exception as exc:
            self._queue.put({"type": "error", "msg": str(exc)})
            _logger.error("분석 오류: %s", exc, exc_info=True)
        finally:
            # ── 큐 대기 처리: pending 이 있으면 연속 실행 ──────────
            with self._analysis_lock:
                pending = self._pending_fault
                self._pending_fault = None
                if pending is not None:
                    self._analysis_running = True          # 연속 분석 유지
                    # _last_analysis_at 은 체인 완료 시 갱신 (아직 아님)
                else:
                    self._analysis_running = False
                    self._last_analysis_at = time.time()   # 체인 완료 → 쿨다운 재시작

            if pending is not None:
                self._queue.put({
                    "type": "analysis_start",
                    "status": pending["status"],
                })
                _logger.warning(
                    "대기 분석 시작: %s TEMP=%.1f°C VIB=%.2f CUR=%.1fA",
                    pending["status"], pending["temp"],
                    pending["vib"], pending["current"],
                )
                threading.Thread(
                    target=self._run_analysis,
                    args=(
                        pending["temp"], pending["vib"], pending["current"],
                        pending["status"], pending["buf"],
                    ),
                    daemon=True,
                ).start()

    def _request_approval(self, interrupt_value: dict) -> bool:
        """분석 스레드에서 호출 — GUI 다이얼로그 결과를 blocking 대기.
        센서 수집 스레드는 이 대기와 무관하게 계속 동작한다.
        """
        self._interrupt_response = None
        self._interrupt_event.clear()
        self._queue.put({"type": "interrupt", "value": interrupt_value})
        self._interrupt_event.wait()
        return bool(self._interrupt_response)

    # ── 폴링 루프 (메인 스레드) ──────────────────────────────────────

    def _poll(self) -> None:
        chart_dirty = False
        try:
            while True:
                ev = self._queue.get_nowait()
                self._handle_event(ev)
                if ev["type"] == "reading":
                    chart_dirty = True
        except queue.Empty:
            pass

        if chart_dirty:
            self._redraw_charts()
        self._tick_uptime()
        self.after(100, self._poll)

    def _handle_event(self, ev: dict) -> None:
        typ = ev["type"]

        if typ == "reading":
            self._stats["readings"] += 1
            self._temp_hist.append(ev["temp"])
            self._vib_hist.append(ev["vib"])
            self._current_hist.append(ev["cur"])

            for key, val, stt in [
                ("temp", ev["temp"], ev["temp_s"]),
                ("vib",  ev["vib"],  ev["vib_s"]),
                ("cur",  ev["cur"],  ev["cur_s"]),
            ]:
                fg = _STATUS_FG[stt]
                self._sensor_labels[key]["val"].config(text=f"{val:.2f}", fg=fg)
                self._sensor_labels[key]["stat"].config(text=stt, fg=fg)

            status = ev["status"]
            bg = _STATUS_BG[status]
            self._overall_card.config(bg=bg)
            self._lbl_overall_hdr.config(bg=bg)
            self._lbl_overall.config(text=status, fg=_STATUS_FG[status], bg=bg)

        elif typ == "analysis_start":
            s = ev["status"]
            if s == "CRITICAL":
                self._stats["criticals"] += 1
            else:
                self._stats["warnings"] += 1
            self._log(f"[{s}] 분석 시작 (모니터링 계속)", tag=s)

        elif typ == "analysis_queued":
            s = ev["status"]
            self._log(
                f"[{s}] 이상 감지 — 현재 분석 완료 후 실행 예정",
                tag=s,
            )

        elif typ == "analysis_done":
            self._stats["analyses"] += 1
            result = ev.get("result") or {}
            cause  = result.get("failure_cause", "—")
            self._log(f"분석 완료  |  추정 원인: {cause}", tag="INFO")

        elif typ == "interrupt":
            self._show_interrupt_dialog(ev["value"])

        elif typ == "error":
            self._log(f"오류: {ev['msg']}", tag="ERROR")

    def _redraw_charts(self) -> None:
        hists = [self._temp_hist, self._vib_hist, self._current_hist]
        for ax, line, hist in zip(self._chart_axes, self._chart_lines, hists):
            data = list(hist)
            if not data:
                continue
            xs = list(range(len(data)))
            line.set_data(xs, data)
            ax.set_xlim(0, max(BUFFER_SECONDS - 1, len(data) - 1))
            lo, hi = min(data), max(data)
            margin = (hi - lo) * 0.15 + 0.5
            ax.set_ylim(lo - margin, hi + margin)
        self._canvas.draw_idle()

    def _tick_uptime(self) -> None:
        elapsed = time.time() - self._stats["start_time"]
        h, rem  = divmod(int(elapsed), 3600)
        m, s    = divmod(rem, 60)
        self._lbl_uptime.config(
            text=(
                f"가동: {h:02d}:{m:02d}:{s:02d}   "
                f"수집: {self._stats['readings']:,}   "
                f"W: {self._stats['warnings']}   "
                f"C: {self._stats['criticals']}   "
                f"분석: {self._stats['analyses']}"
            )
        )

    def _show_interrupt_dialog(self, interrupt_value: dict) -> None:
        question = interrupt_value.get("question", "비상 정지를 승인하시겠습니까?")
        approved = messagebox.askyesno(
            "비상 정지 승인 필요",
            question,
            icon="warning",
        )
        self._interrupt_response = approved
        self._interrupt_event.set()

    def _log(self, msg: str, tag: str = "") -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self._log_text.config(state="normal")
        self._log_text.insert("end", f"[{ts}]  {msg}\n", tag or ())
        self._log_text.see("end")
        self._log_text.config(state="disabled")

    def _on_close(self) -> None:
        self._interrupt_response = False
        self._interrupt_event.set()
        self.destroy()


def run_gui(
    equipment_id: str = "PRESS-01",
    log_level: str = "WARNING",
    cooldown: int | None = None,
    sensor_interval: float | None = None,
) -> None:
    from monitoring.infrastructure.log import setup_logging
    setup_logging(log_level)
    app = MonitorApp(
        equipment_id=equipment_id,
        cooldown=cooldown,
        sensor_interval=sensor_interval,
    )
    app.mainloop()
