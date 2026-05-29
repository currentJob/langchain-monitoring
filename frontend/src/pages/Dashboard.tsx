import type { EquipmentInfo, EquipmentState, EventEntry, SensorStatus } from '../types'
import EquipmentCard from '../components/EquipmentCard'

const TYPE_COLOR: Record<string, string> = {
  analysis_start:     'text-blue-400',
  analysis_done:      'text-green-400',
  analysis_queued:    'text-amber-400',
  analysis_error:     'text-red-400',
  interrupt_response: 'text-purple-400',
  interrupt_timeout:  'text-orange-400',
}
const TYPE_LABEL: Record<string, string> = {
  analysis_start:     '분석시작',
  analysis_done:      '분석완료',
  analysis_queued:    '분석대기',
  analysis_error:     '분석오류',
  interrupt_response: '승인응답',
  interrupt_timeout:  '시간초과',
}
const STATUS_DOT: Record<SensorStatus, string> = {
  NORMAL: 'bg-green-500', WARNING: 'bg-amber-500', CRITICAL: 'bg-red-500',
}

export default function Dashboard({
  equipmentList, states, globalEvents, onSelect,
}: {
  equipmentList: EquipmentInfo[]
  states: Record<string, EquipmentState>
  globalEvents: EventEntry[]
  onSelect: (id: string) => void
}) {
  // Summary counts
  const statuses   = equipmentList.map(e => states[e.id]?.sensor?.status ?? 'NORMAL')
  const normalCnt  = statuses.filter(s => s === 'NORMAL').length
  const warnCnt    = statuses.filter(s => s === 'WARNING').length
  const critCnt    = statuses.filter(s => s === 'CRITICAL').length
  const analysisCnt = Object.values(states).filter(s => s.sensor?.analysis_running).length

  const summaryCards = [
    { label: '전체 설비', value: equipmentList.length, color: 'text-slate-200',  bg: 'bg-slate-500/10 border-slate-500/20' },
    { label: '정상',     value: normalCnt,             color: 'text-green-400',  bg: 'bg-green-500/10 border-green-500/20' },
    { label: '경고',     value: warnCnt,               color: 'text-amber-400',  bg: 'bg-amber-500/10 border-amber-500/20' },
    { label: '위험',     value: critCnt,               color: 'text-red-400',    bg: 'bg-red-500/10   border-red-500/20'   },
    { label: 'LLM 분석', value: analysisCnt,           color: 'text-blue-400',   bg: 'bg-blue-500/10  border-blue-500/20'  },
  ] as const

  if (equipmentList.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center h-64 gap-3 text-slate-600">
        <div className="text-4xl">⚙</div>
        <div className="text-sm">서버에 연결 중…</div>
      </div>
    )
  }

  return (
    <div className="space-y-5 max-w-[1400px]">
      {/* Summary bar */}
      <div className="grid grid-cols-3 sm:grid-cols-5 gap-3">
        {summaryCards.map(({ label, value, color, bg }) => (
          <div key={label} className={`border rounded-xl px-4 py-3 ${bg}`}>
            <div className="text-[11px] text-slate-500 mb-0.5">{label}</div>
            <div className={`text-2xl font-bold font-mono tabular-nums ${color}`}>{value}</div>
          </div>
        ))}
      </div>

      {/* Equipment grid */}
      <div>
        <div className="text-xs text-slate-500 uppercase tracking-widest mb-3">설비 현황</div>
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {equipmentList.map(eq => (
            <EquipmentCard
              key={eq.id}
              info={eq}
              state={states[eq.id] ?? { sensor: null, history: [], events: [], interrupt: null }}
              onClick={() => onSelect(eq.id)}
            />
          ))}
        </div>
      </div>

      {/* Recent global events */}
      <div>
        <div className="text-xs text-slate-500 uppercase tracking-widest mb-3">
          최근 이벤트
          <span className="ml-2 text-slate-700 normal-case">(전체 설비)</span>
        </div>
        <div className="bg-[#111827] border border-[#1f2937] rounded-xl overflow-hidden">
          {globalEvents.length === 0 ? (
            <div className="text-slate-600 text-xs text-center py-8">이벤트 없음</div>
          ) : (
            <div className="divide-y divide-[#1f2937]">
              {globalEvents.slice(0, 20).map(ev => (
                <div key={ev.id} className="flex items-start gap-3 px-4 py-3">
                  <div className="flex-shrink-0 pt-0.5">
                    {ev.status ? (
                      <span className={`w-2 h-2 rounded-full block ${STATUS_DOT[ev.status]}`} />
                    ) : (
                      <span className="w-2 h-2 rounded-full block bg-slate-600" />
                    )}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-0.5">
                      <span className={`text-[11px] font-semibold ${TYPE_COLOR[ev.type] ?? 'text-slate-400'}`}>
                        {TYPE_LABEL[ev.type] ?? ev.type}
                      </span>
                      <span className="text-[10px] text-slate-600 bg-[#1f2937] px-1.5 py-0.5 rounded font-mono">
                        {ev.equipment_id}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-400 truncate">{ev.message}</div>
                  </div>
                  <div className="text-[10px] text-slate-600 font-mono flex-shrink-0">{ev.time}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
