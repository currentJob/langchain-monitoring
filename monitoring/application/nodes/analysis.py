import logging

from monitoring.domain.sensor import evaluate_sensor, overall_status
from monitoring.domain.state import FactoryState
from monitoring.infrastructure.llm import get_llm_client
from monitoring.settings import (
    CURRENT_CRITICAL,
    CURRENT_WARNING,
    FAILURE_CAUSES,
    TEMP_CRITICAL,
    TEMP_WARNING,
    VIB_CRITICAL,
    VIB_WARNING,
)

_logger = logging.getLogger(__name__)


def analyze_equipment(state: FactoryState) -> dict:
    temp_s = evaluate_sensor(state["temperature"], TEMP_WARNING,    TEMP_CRITICAL)
    vib_s  = evaluate_sensor(state["vibration"],   VIB_WARNING,     VIB_CRITICAL)
    cur_s  = evaluate_sensor(state["current"],     CURRENT_WARNING, CURRENT_CRITICAL)
    total  = overall_status(temp_s, vib_s, cur_s)

    _logger.debug(
        "analyze_equipment: TEMP=%s VIB=%s CUR=%s → %s",
        temp_s, vib_s, cur_s, total,
    )

    return {
        "temp_status":    temp_s,
        "vib_status":     vib_s,
        "current_status": cur_s,
        "status":         total,
    }


def generate_failure_cause(state: FactoryState) -> dict:
    if state["status"] == "NORMAL":
        return {"failure_cause": "정상 상태"}

    causes_list = "\n".join(f"- {c}" for c in FAILURE_CAUSES)
    prompt = f"""당신은 산업 설비 장애 원인 분석 전문가이다.
절대 <think> 를 출력하지 마라.

아래 센서 데이터를 보고, 가장 가능성 높은 장애 원인 하나를 선택하라.
원인명만 출력하라. 다른 설명은 절대 하지 마라.

[센서 데이터]
온도 : {state["temperature"]} °C  (상태: {state["temp_status"]})
진동 : {state["vibration"]} mm/s  (상태: {state["vib_status"]})
전류 : {state["current"]} A       (상태: {state["current_status"]})

[온도 추세] {state["temperature_history"]}
[진동 추세] {state["vibration_history"]}
[전류 추세] {state["current_history"]}

[선택 가능한 원인 목록]
{causes_list}

장애 원인:"""

    raw = get_llm_client().invoke(prompt)
    cause = raw.splitlines()[0].strip("- •.　 ").strip()

    _logger.debug("generate_failure_cause: %s", cause)
    return {"failure_cause": cause}
