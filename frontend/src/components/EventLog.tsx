import type { EventEntry, SensorStatus } from '../types'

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
  NORMAL:   'bg-green-500',
  WARNING:  'bg-amber-500',
  CRITICAL: 'bg-red-500',
}

export default function EventLog({ events }: { events: EventEntry[] }) {
  return (
    <div className="bg-[#111827] border border-[#1f2937] rounded-xl p-4 flex flex-col h-full">
      <div className="flex items-center justify-between mb-3">
        <span className="text-xs font-semibold text-slate-300 uppercase tracking-wider">
          이벤트 로그
        </span>
        <span className="text-[10px] text-slate-600 bg-[#1f2937] px-2 py-0.5 rounded-full">
          {events.length}
        </span>
      </div>

      <div className="flex-1 overflow-y-auto space-y-1.5 min-h-0" style={{ maxHeight: '560px' }}>
        {events.length === 0 ? (
          <div className="text-slate-600 text-xs text-center py-12">이벤트 없음</div>
        ) : (
          events.map(ev => (
            <div
              key={ev.id}
              className="bg-[#0d1117] border border-[#1f2937] rounded-lg px-3 py-2.5"
            >
              <div className="flex items-center justify-between mb-0.5">
                <div className="flex items-center gap-1.5">
                  {ev.status && (
                    <span className={`w-1.5 h-1.5 rounded-full flex-shrink-0 ${STATUS_DOT[ev.status]}`} />
                  )}
                  <span className={`text-[11px] font-semibold ${TYPE_COLOR[ev.type] ?? 'text-slate-400'}`}>
                    {TYPE_LABEL[ev.type] ?? ev.type}
                  </span>
                </div>
                <span className="text-[10px] text-slate-600 font-mono">{ev.time}</span>
              </div>
              <div className="text-[11px] text-slate-400 leading-relaxed">{ev.message}</div>
              {ev.report && (
                <details className="mt-1.5">
                  <summary className="text-[10px] text-slate-500 cursor-pointer hover:text-slate-300 select-none">
                    보고서 보기 ▸
                  </summary>
                  <pre className="mt-1.5 text-[10px] text-slate-400 whitespace-pre-wrap leading-relaxed border-t border-[#1f2937] pt-1.5 font-mono">
                    {ev.report}
                  </pre>
                </details>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  )
}
