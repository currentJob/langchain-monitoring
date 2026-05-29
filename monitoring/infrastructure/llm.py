import logging
import re
import time

from langchain_openai import ChatOpenAI

from monitoring.settings import (
    LLM_API_KEY,
    LLM_BASE_URL,
    LLM_MAX_RETRIES,
    LLM_MODEL,
    LLM_RETRY_DELAY,
)

_logger = logging.getLogger(__name__)


class LLMClient:
    """재시도·<think> 제거를 내장한 LLM 래퍼."""

    def __init__(self) -> None:
        self._llm = ChatOpenAI(
            model=LLM_MODEL,
            base_url=LLM_BASE_URL,
            api_key=LLM_API_KEY,
            temperature=0,
        )

    def invoke(self, prompt: str) -> str:
        last_err: Exception | None = None
        for attempt in range(LLM_MAX_RETRIES):
            try:
                result = self._llm.invoke(prompt)
                text = re.sub(r"<think>.*?</think>", "", result.content, flags=re.DOTALL)
                return text.strip()
            except Exception as exc:
                last_err = exc
                _logger.warning(
                    "LLM 호출 실패 (시도 %d/%d): %s",
                    attempt + 1, LLM_MAX_RETRIES, exc,
                )
                if attempt < LLM_MAX_RETRIES - 1:
                    time.sleep(LLM_RETRY_DELAY * (2 ** attempt))
        raise RuntimeError(f"LLM 호출 {LLM_MAX_RETRIES}회 모두 실패: {last_err}")


# ── 싱글턴 접근자 ─────────────────────────────────────────────────────

_instance: LLMClient | None = None


def get_llm_client() -> LLMClient:
    global _instance
    if _instance is None:
        _instance = LLMClient()
    return _instance
