import { useCallback, useEffect, useRef, useState } from 'react'
import type {
  EquipmentInfo, EquipmentState, EventEntry,
  InterruptValue, Page, SensorSnapshot, SensorStatus,
} from './types'
import Header from './components/Header'
import InterruptModal from './components/InterruptModal'
import Sidebar from './components/Sidebar'
import Dashboard from './pages/Dashboard'
import EquipmentDetail from './pages/EquipmentDetail'

const WS_URL   = `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`
const MAX_HIST = 60
const MAX_EVT  = 150
const MAX_GLOB = 300

let _id = 0

const EMPTY: EquipmentState = { sensor: null, history: [], events: [], interrupt: null }

function overall(states: Record<string, EquipmentState>): SensorStatus {
  const ss = Object.values(states).map(s => s.sensor?.status ?? 'NORMAL')
  if (ss.some(s => s === 'CRITICAL')) return 'CRITICAL'
  if (ss.some(s => s === 'WARNING'))  return 'WARNING'
  return 'NORMAL'
}

function makeEntry(
  type: string,
  eqId: string,
  msg: Record<string, unknown>,
  time: string,
): EventEntry | null {
  const base = { id: _id++, equipment_id: eqId, time, type }
  switch (type) {
    case 'analysis_start':
      return { ...base, status: msg.status as SensorStatus,
        message: msg.chained ? `[${msg.status}] 대기 분석 시작` : `[${msg.status}] 감지 — 분석 시작` }
    case 'analysis_done':
      return { ...base, status: msg.status as SensorStatus,
        message: `[${msg.status}] 분석 완료`, report: msg.report as string }
    case 'analysis_queued':
      return { ...base, status: msg.status as SensorStatus,
        message: `[${msg.status}] 이상 감지 — 분석 대기 큐 등록` }
    case 'analysis_error':
      return { ...base, message: `분석 오류: ${msg.error as string}` }
    case 'interrupt_timeout':
      return { ...base, message: '승인 시간 초과 — 비상 정지 자동 거부' }
    default:
      return null
  }
}

export default function App() {
  const [equipmentList, setEquipmentList] = useState<EquipmentInfo[]>([])
  const [states, setStates]               = useState<Record<string, EquipmentState>>({})
  const [globalEvents, setGlobalEvents]   = useState<EventEntry[]>([])
  const [connected, setConnected]         = useState(false)
  const [page, setPage]                   = useState<Page>({ type: 'dashboard' })
  const wsRef = useRef<WebSocket | null>(null)

  // ── 설비 목록 로드 ─────────────────────────────────────────────────
  useEffect(() => {
    fetch('/api/equipment')
      .then(r => r.json())
      .then((data: EquipmentInfo[]) => setEquipmentList(data))
      .catch(() => {})
  }, [])

  // ── WebSocket ──────────────────────────────────────────────────────
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>

    const connect = () => {
      const ws = new WebSocket(WS_URL)
      wsRef.current = ws

      ws.onopen  = () => setConnected(true)
      ws.onclose = () => { setConnected(false); timer = setTimeout(connect, 3000) }
      ws.onerror = () => ws.close()

      ws.onmessage = (e: MessageEvent) => {
        const msg  = JSON.parse(e.data as string) as Record<string, unknown>
        const type = msg.type as string
        const eqId = msg.equipment_id as string
        const now  = new Date().toLocaleTimeString('ko-KR')

        // 센서 데이터 (고빈도 — 이벤트 로그 불필요)
        if (type === 'sensor') {
          const snap = msg as unknown as SensorSnapshot
          setStates(prev => {
            const eq = prev[eqId] ?? EMPTY
            return {
              ...prev,
              [eqId]: { ...eq, sensor: snap, history: [...eq.history, snap].slice(-MAX_HIST) },
            }
          })
          return
        }

        // 인터럽트 요청
        if (type === 'interrupt') {
          setStates(prev => ({
            ...prev,
            [eqId]: { ...(prev[eqId] ?? EMPTY), interrupt: msg.value as InterruptValue },
          }))
          return
        }

        // 나머지 이벤트 → 로그
        const entry = makeEntry(type, eqId, msg, now)
        if (!entry) return

        if (type === 'interrupt_timeout') {
          setStates(prev => ({
            ...prev,
            [eqId]: {
              ...(prev[eqId] ?? EMPTY),
              interrupt: null,
              events: [entry, ...(prev[eqId]?.events ?? [])].slice(0, MAX_EVT),
            },
          }))
        } else {
          setStates(prev => ({
            ...prev,
            [eqId]: {
              ...(prev[eqId] ?? EMPTY),
              events: [entry, ...(prev[eqId]?.events ?? [])].slice(0, MAX_EVT),
            },
          }))
        }

        setGlobalEvents(prev => [entry, ...prev].slice(0, MAX_GLOB))
      }
    }

    connect()
    return () => { clearTimeout(timer); wsRef.current?.close() }
  }, [])

  const send = useCallback((msg: object) => wsRef.current?.send(JSON.stringify(msg)), [])

  // ── 인터럽트 승인 ──────────────────────────────────────────────────
  const handleApprove = useCallback((eqId: string, approved: boolean) => {
    send({ type: 'interrupt_response', equipment_id: eqId, approved })
    const entry: EventEntry = {
      id:           _id++,
      equipment_id: eqId,
      time:         new Date().toLocaleTimeString('ko-KR'),
      type:         'interrupt_response',
      message:      approved ? '비상 정지 승인됨' : '비상 정지 거부됨',
    }
    setGlobalEvents(prev => [entry, ...prev].slice(0, MAX_GLOB))
    setStates(prev => ({
      ...prev,
      [eqId]: {
        ...(prev[eqId] ?? EMPTY),
        interrupt: null,
        events: [entry, ...(prev[eqId]?.events ?? [])].slice(0, MAX_EVT),
      },
    }))
  }, [send])

  // ── 파생 값 ────────────────────────────────────────────────────────
  const overallStatus   = overall(states)
  const analysisCount   = Object.values(states).filter(s => s.sensor?.analysis_running).length
  const interruptEntry  = Object.entries(states).find(([, s]) => s.interrupt !== null)
  const detailInfo      = page.type === 'detail'
    ? equipmentList.find(e => e.id === page.equipmentId)
    : undefined

  return (
    <div className="h-screen flex flex-col bg-[#0b0f1a] text-slate-100 overflow-hidden">
      <Header
        overallStatus={overallStatus}
        analysisCount={analysisCount}
        connected={connected}
        equipmentCount={equipmentList.length}
      />

      <div className="flex flex-1 overflow-hidden">
        <Sidebar
          equipmentList={equipmentList}
          states={states}
          page={page}
          onNavigate={setPage}
        />

        <main className="flex-1 overflow-y-auto p-4">
          {page.type === 'dashboard' ? (
            <Dashboard
              equipmentList={equipmentList}
              states={states}
              globalEvents={globalEvents}
              onSelect={(id) => setPage({ type: 'detail', equipmentId: id })}
            />
          ) : (
            detailInfo ? (
              <EquipmentDetail
                info={detailInfo}
                state={states[page.equipmentId] ?? EMPTY}
                onBack={() => setPage({ type: 'dashboard' })}
              />
            ) : (
              <div className="flex items-center justify-center h-full text-slate-500">
                설비를 찾을 수 없습니다
              </div>
            )
          )}
        </main>
      </div>

      {interruptEntry && (
        <InterruptModal
          value={interruptEntry[1].interrupt!}
          onApprove={(approved) => handleApprove(interruptEntry[0], approved)}
        />
      )}
    </div>
  )
}
