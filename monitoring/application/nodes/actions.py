import logging

from langgraph.types import interrupt

from monitoring.domain.state import FactoryState

_logger = logging.getLogger(__name__)


def route_status(state: FactoryState) -> str:
    if state["status"] == "CRITICAL":
        return "emergency_stop"
    if state["status"] == "WARNING":
        return "warning_action"
    return "normal_action"


def emergency_stop(state: FactoryState) -> dict:
    _logger.critical(
        "비상 정지 요청: %s — TEMP=%.1f°C VIB=%.2f CUR=%.1fA",
        state["equipment_id"], state["temperature"],
        state["vibration"], state["current"],
    )

    approved: bool = interrupt({
        "question": (
            f"[CRITICAL] 설비 {state['equipment_id']} 비상 정지를 실행하시겠습니까?\n"
            f"  온도 {state['temperature']} °C  "
            f"진동 {state['vibration']} mm/s  "
            f"전류 {state['current']} A"
        )
    })

    if approved:
        _logger.warning("비상 정지 승인: %s", state["equipment_id"])
        return {
            "action_result": (
                "EMERGENCY STOP EXECUTED / "
                "ALARM SENT / "
                "OPERATOR NOTIFIED"
            )
        }

    _logger.warning("비상 정지 거부 — 수동 점검 전환: %s", state["equipment_id"])
    return {"action_result": "OPERATOR DECLINED STOP / MANUAL INSPECTION SCHEDULED"}


def warning_action(state: FactoryState) -> dict:
    _logger.debug("warning_action: %s", state["equipment_id"])
    return {"action_result": "WARNING RECORDED / INSPECTION REQUEST CREATED"}


def normal_action(state: FactoryState) -> dict:
    _logger.debug("normal_action: %s", state["equipment_id"])
    return {"action_result": "NO ACTION REQUIRED"}
