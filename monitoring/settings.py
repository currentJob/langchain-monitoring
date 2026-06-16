import os

from dotenv import load_dotenv

load_dotenv()  # .env 파일이 있으면 로드 (없어도 무시)

# ── LLM ──────────────────────────────────────────────────────────────
LLM_MODEL        = os.getenv("LLM_MODEL",        "Qwen/Qwen3-14B-FP8")
LLM_BASE_URL     = os.getenv("LLM_BASE_URL",     "http://192.168.80.27:5001/v1")
LLM_API_KEY      = os.getenv("LLM_API_KEY",      "EMPTY")
LLM_MAX_TOKENS   = int(os.getenv("LLM_MAX_TOKENS", "8192"))
LLM_CODE_CONTEXT_CHARS = int(os.getenv("LLM_CODE_CONTEXT_CHARS", "24000"))
LLM_EDIT_CONTEXT_CHARS = int(os.getenv("LLM_EDIT_CONTEXT_CHARS", "6000"))
LLM_EDIT_MAX_TOKENS = int(os.getenv("LLM_EDIT_MAX_TOKENS", "8192"))
CODE_CHAT_MAX_CONTINUATIONS = int(os.getenv("CODE_CHAT_MAX_CONTINUATIONS", "5"))
LLM_MAX_RETRIES  = int(os.getenv("LLM_MAX_RETRIES", "3"))
LLM_RETRY_DELAY  = int(os.getenv("LLM_RETRY_DELAY", "2"))

# ── 저장소 ────────────────────────────────────────────────────────────
DB_PATH            = "events.db"
MAX_SIMILAR_EVENTS = 5

# ── 상시 모니터링 ─────────────────────────────────────────────────────
ANALYSIS_COOLDOWN = 120   # 분석 후 재발동 억제 시간(초)
BUFFER_SECONDS    = 60    # 추세 버퍼 (샘플 수)

# ── 센서 임계값 ───────────────────────────────────────────────────────
TEMP_WARNING     = 80
TEMP_CRITICAL    = 90
VIB_WARNING      = 10
VIB_CRITICAL     = 12
CURRENT_WARNING  = 50
CURRENT_CRITICAL = 60

# ── 유사도 정규화 기준 (센서 최대 범위) ──────────────────────────────
TEMP_MAX    = 110.0
VIB_MAX     = 10.0
CURRENT_MAX = 60.0

# ── 가우시안 센서 생성 파라미터 ──────────────────────────────────────
# 평균을 임계값보다 충분히 낮게 → 장애는 수분에 1회 수준
SENSOR_TEMP_MU,    SENSOR_TEMP_SIGMA    = 60.0, 4.0   # WARNING 70 / CRITICAL 90
SENSOR_VIB_MU,     SENSOR_VIB_SIGMA     = 3.2,  1.2   # WARNING  6 / CRITICAL  8
SENSOR_CURRENT_MU, SENSOR_CURRENT_SIGMA = 25.0, 5.0   # WARNING 40 / CRITICAL 50

# ── 장애 원인 후보 ────────────────────────────────────────────────────
FAILURE_CAUSES = [
    "베어링 마모",
    "냉각팬 고장",
    "모터 과부하",
    "축 정렬 불량",
    "윤활 부족",
    "전원 불안정",
    "인버터 이상",
    "센서 오작동",
]
