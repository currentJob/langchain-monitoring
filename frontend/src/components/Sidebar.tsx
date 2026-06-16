import type { EquipmentInfo, EquipmentState, Page, SensorStatus } from '../types'

const DOT: Record<SensorStatus, string> = {
  NORMAL:   'bg-green-500',
  WARNING:  'bg-amber-500 animate-[pulse_1.5s_ease-in-out_infinite]',
  CRITICAL: 'bg-red-500 animate-pulse',
}

export default function Sidebar({
  equipmentList, states, page, onNavigate,
}: {
  equipmentList: EquipmentInfo[]
  states: Record<string, EquipmentState>
  page: Page
  onNavigate: (p: Page) => void
}) {
  const isDashboard = page.type === 'dashboard'
  const isChat      = page.type === 'chat'

  return (
    <aside className="w-52 flex-shrink-0 bg-[#0d1117] border-r border-[#1f2937] flex flex-col py-3 overflow-y-auto">
      {/* Dashboard */}
      <div className="px-2 space-y-0.5">
        <button
          onClick={() => onNavigate({ type: 'dashboard' })}
          className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm transition-colors ${
            isDashboard
              ? 'bg-blue-600/20 text-blue-300 font-medium'
              : 'text-slate-400 hover:text-slate-200 hover:bg-[#1f2937]'
          }`}
        >
          <span className="text-base leading-none">⊞</span>
          <span>대시보드</span>
        </button>
        <button
          onClick={() => onNavigate({ type: 'chat' })}
          className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm transition-colors ${
            isChat
              ? 'bg-blue-600/20 text-blue-300 font-medium'
              : 'text-slate-400 hover:text-slate-200 hover:bg-[#1f2937]'
          }`}
        >
          <span className="text-base leading-none">🔍</span>
          <span>코드 어시스턴트</span>
        </button>
      </div>

      {/* Divider + Equipment list header */}
      {equipmentList.length > 0 && (
        <>
          <div className="mx-3 my-3 border-t border-[#1f2937]" />
          <div className="px-5 mb-1.5 text-[10px] text-slate-600 uppercase tracking-widest">
            설비 ({equipmentList.length})
          </div>

          <div className="px-2 space-y-0.5">
            {equipmentList.map(eq => {
              const status  = states[eq.id]?.sensor?.status ?? 'NORMAL'
              const running = states[eq.id]?.sensor?.analysis_running ?? false
              const isActive = page.type === 'detail' && page.equipmentId === eq.id

              return (
                <button
                  key={eq.id}
                  onClick={() => onNavigate({ type: 'detail', equipmentId: eq.id })}
                  className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-left transition-colors ${
                    isActive
                      ? 'bg-[#1f2937] text-slate-100'
                      : 'text-slate-400 hover:text-slate-200 hover:bg-[#161d2c]'
                  }`}
                >
                  <span className={`w-2 h-2 rounded-full flex-shrink-0 mt-0.5 ${DOT[status]}`} />
                  <div className="min-w-0 flex-1">
                    <div className="text-xs font-medium truncate leading-tight">{eq.id}</div>
                    <div className="text-[10px] text-slate-600 truncate leading-tight">
                      {eq.name || eq.type || '—'}
                    </div>
                  </div>
                  {running && (
                    <span className="w-1.5 h-1.5 rounded-full bg-blue-500 animate-pulse flex-shrink-0" />
                  )}
                </button>
              )
            })}
          </div>
        </>
      )}

      {/* Spacer */}
      <div className="flex-1" />

      {/* Bottom hint */}
      <div className="px-5 pb-2 text-[10px] text-slate-700">
        equipment.json 으로<br />설비 추가 가능
      </div>
    </aside>
  )
}
