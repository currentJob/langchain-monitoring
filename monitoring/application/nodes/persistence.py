import json
import logging
from datetime import datetime

from monitoring.domain.state import FactoryState
from monitoring.infrastructure.pdf import PDFRenderer
from monitoring.infrastructure.repository import get_repository

_logger = logging.getLogger(__name__)
_pdf = PDFRenderer()


def save_event_node(state: FactoryState) -> dict:
    get_repository().save(state)
    _logger.debug("이벤트 DB 저장: %s status=%s", state["equipment_id"], state["status"])
    return {}


def generate_report(state: FactoryState) -> dict:
    report = f"""
==================================================
                장비 장애 리포트
==================================================

설비 ID   : {state["equipment_id"]}
작성 일시 : {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

--------------------------------------------------
[ 현재 상태 ]
--------------------------------------------------
최종 상태 : {state["status"]}
온도 상태 : {state["temp_status"]}
진동 상태 : {state["vib_status"]}
전류 상태 : {state["current_status"]}

--------------------------------------------------
[ 센서 데이터 ]
--------------------------------------------------
온도      : {state["temperature"]} °C
진동      : {state["vibration"]} mm/s
전류      : {state["current"]} A

--------------------------------------------------
[ 센서 추세 — 최근 {len(state["temperature_history"])}초 ]
--------------------------------------------------
온도 추세 : {state["temperature_history"]}
진동 추세 : {state["vibration_history"]}
전류 추세 : {state["current_history"]}

--------------------------------------------------
[ 장애 원인 ]
--------------------------------------------------
{state["failure_cause"]}

--------------------------------------------------
[ 유사 장애 이력 ]
--------------------------------------------------
{json.dumps(state["similar_histories"], ensure_ascii=False, indent=2)}

--------------------------------------------------
[ AI 분석 결과 ]
--------------------------------------------------
{state["llm_analysis"]}

--------------------------------------------------
[ 시스템 조치 결과 ]
--------------------------------------------------
{state["action_result"]}

==================================================
"""

    filename = _pdf.save(report, state["equipment_id"])
    _logger.info("PDF 리포트 저장: %s", filename)
    return {"report": report}
