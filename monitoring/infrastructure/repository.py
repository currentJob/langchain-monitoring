import json
import math
import sqlite3
from datetime import datetime

from monitoring.settings import DB_PATH, TEMP_MAX, VIB_MAX, CURRENT_MAX, MAX_SIMILAR_EVENTS

class EventRepository:
    """SQLite 기반 이벤트 저장소."""

    def __init__(self, db_path: str = DB_PATH) -> None:
        self._path = db_path

    def init(self) -> None:
        with self._connect() as con:
            con.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    id               INTEGER PRIMARY KEY AUTOINCREMENT,
                    equipment_id     TEXT    NOT NULL,
                    temperature      REAL,
                    vibration        REAL,
                    current          REAL,
                    temperature_history TEXT,
                    vibration_history   TEXT,
                    current_history     TEXT,
                    temp_status      TEXT,
                    vib_status       TEXT,
                    current_status   TEXT,
                    status           TEXT,
                    failure_cause    TEXT,
                    llm_analysis     TEXT,
                    created_at       TEXT
                )
            """)

    def save(self, state: dict) -> None:
        with self._connect() as con:
            con.execute("""
                INSERT INTO events (
                    equipment_id,
                    temperature, vibration, current,
                    temperature_history, vibration_history, current_history,
                    temp_status, vib_status, current_status,
                    status, failure_cause, llm_analysis, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                state["equipment_id"],
                state["temperature"], state["vibration"], state["current"],
                json.dumps(state["temperature_history"]),
                json.dumps(state["vibration_history"]),
                json.dumps(state["current_history"]),
                state["temp_status"], state["vib_status"], state["current_status"],
                state["status"], state["failure_cause"], state["llm_analysis"],
                str(datetime.now()),
            ))

    def find_similar(
        self,
        temperature: float,
        vibration: float,
        current: float,
    ) -> list:
        """정규화된 유클리드 거리 기준 가장 유사한 과거 이벤트 반환."""
        with self._connect() as con:
            rows = con.execute("""
                SELECT equipment_id, temperature, vibration, current,
                       status, failure_cause
                FROM events
            """).fetchall()

        target = {"temperature": temperature, "vibration": vibration, "current": current}
        results = []
        for row in rows:
            candidate = {
                "temperature": row["temperature"],
                "vibration":   row["vibration"],
                "current":     row["current"],
            }
            results.append({
                "similarity_score": round(self._distance(target, candidate), 4),
                "equipment_id":  row["equipment_id"],
                "temperature":   row["temperature"],
                "vibration":     row["vibration"],
                "current":       row["current"],
                "status":        row["status"],
                "failure_cause": row["failure_cause"],
            })

        results.sort(key=lambda x: x["similarity_score"])
        return results[:MAX_SIMILAR_EVENTS]

    # ── 내부 ──────────────────────────────────────────────────────────

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self._path)
        con.row_factory = sqlite3.Row
        return con

    @staticmethod
    def _distance(a: dict, b: dict) -> float:
        t = (a["temperature"] - b["temperature"]) / TEMP_MAX
        v = (a["vibration"]   - b["vibration"])   / VIB_MAX
        c = (a["current"]     - b["current"])     / CURRENT_MAX
        return math.sqrt(t**2 + v**2 + c**2)


# ── 싱글턴 접근자 ─────────────────────────────────────────────────────

_instance: EventRepository | None = None

def get_repository() -> EventRepository:
    global _instance
    if _instance is None:
        _instance = EventRepository()
    return _instance
