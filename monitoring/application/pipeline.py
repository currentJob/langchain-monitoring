from datetime import datetime
from typing import Callable, Sequence

from langgraph.types import Command


def run_analysis(
    app,
    equipment_id: str,
    temp: float,
    vib: float,
    current: float,
    buffer: Sequence,          # list 또는 deque 모두 허용 (스냅샷 전달용)
    on_interrupt: Callable[[dict], bool],
) -> dict | None:
    """LangGraph 분석 파이프라인 실행 유스케이스.

    CRITICAL 발생 시 on_interrupt 콜백으로 인간 승인 여부를 위임한다.
    buffer는 호출 시점의 스냅샷(list)을 전달해야 thread-safe하다.
    """
    readings = list(buffer)
    initial_state = {
        "equipment_id":        equipment_id,
        "temperature":         temp,
        "vibration":           vib,
        "current":             current,
        "temperature_history": [r["temperature"] for r in readings],
        "vibration_history":   [r["vibration"]   for r in readings],
        "current_history":     [r["current"]     for r in readings],
    }

    thread_id = f"{equipment_id}_{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
    config    = {"configurable": {"thread_id": thread_id}}

    result = app.invoke(initial_state, config=config)

    while True:
        snapshot   = app.get_state(config)
        if not snapshot.next:
            break
        interrupts = [i for task in snapshot.tasks for i in task.interrupts]
        if not interrupts:
            break

        approved = on_interrupt(interrupts[0].value)
        result   = app.invoke(Command(resume=approved), config=config)

    return result
