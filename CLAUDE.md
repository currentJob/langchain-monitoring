# langchain-monitoring

공장 설비 실시간 모니터링 시스템. LangGraph AI 파이프라인 + FastAPI WebSocket 백엔드 + React 프론트엔드.

## 하네스: 설비 모니터링 개발

**목표:** 백엔드(Python/LangGraph/FastAPI) · 프론트엔드(React/TypeScript) · AI 파이프라인(LangGraph/LLM) 세 영역을 전문 에이전트 팀으로 효율적으로 개발한다.

**트리거:** 이 프로젝트 개발 작업 요청 시 아래 스킬을 사용하라. 단순 질문은 직접 응답 가능.

| 요청 유형 | 사용 스킬 |
|---------|---------|
| 백엔드만 (API, DB, 설정, 임계값) | `backend-dev` |
| 프론트엔드만 (UI, 차트, 컴포넌트) | `frontend-dev` |
| AI 파이프라인 (LangGraph, 프롬프트) | `ai-pipeline` |
| 복합 작업 또는 불분명한 경우 | `monitoring-orchestrator` |

## 앱 실행

```bash
# 기본 실행 (웹 서버)
python main.py

# 빠른 테스트 (쿨다운·인터벌 단축)
python main.py --cooldown 10 --sensor-interval 0.5 --log-level DEBUG

# 터미널 모드 (단일 설비)
python main.py --terminal

# 프론트엔드 개발 서버
cd frontend && npm run dev

# 프론트엔드 빌드
cd frontend && npm run build
```

**변경 이력:**
| 날짜 | 변경 내용 | 대상 | 사유 |
|------|----------|------|------|
| 2026-06-16 | 초기 하네스 구성 | 전체 | - |
| 2026-06-16 | GUI 완전 제거, 웹 서버를 기본 실행으로 변경 | main.py, gui.py | GUI 불필요 |
| 2026-06-16 | vLLM SSE 채팅봇 추가 | web_server.py, Chat.tsx, Sidebar.tsx | AI 채팅 기능 |
