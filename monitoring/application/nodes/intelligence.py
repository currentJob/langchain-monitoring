import json
import logging
import textwrap

from monitoring.domain.state import FactoryState
from monitoring.infrastructure.llm import get_llm_client

_logger = logging.getLogger(__name__)


def llm_analysis(state: FactoryState) -> dict:
    _logger.debug("llm_analysis 시작: %s", state["equipment_id"])

    prompt = f"""당신은 산업 설비 장애 분석 AI이다.
절대 <think> 를 출력하지 마라.

[현재 센서값]
온도: {state["temperature"]} °C  진동: {state["vibration"]} mm/s  전류: {state["current"]} A

[센서 추세 — 최근 {len(state["temperature_history"])}초]
온도 : {state["temperature_history"]}
진동 : {state["vibration_history"]}
전류 : {state["current_history"]}

[상태]
온도: {state["temp_status"]}  진동: {state["vib_status"]}  전류: {state["current_status"]}
최종: {state["status"]}

[추정 장애 원인]
{state["failure_cause"]}

[유사 장애 이력]
{json.dumps(state["similar_histories"], ensure_ascii=False, indent=2)}

현재 상태와 과거 패턴의 유사성을 분석하고,
가능한 원인과 권장 조치를 5줄 이내로 설명하라."""

    analysis = get_llm_client().invoke(prompt)
    analysis = "\n".join(textwrap.wrap(analysis, width=70))

    _logger.debug("llm_analysis 완료: %s", state["equipment_id"])
    return {"llm_analysis": analysis}
