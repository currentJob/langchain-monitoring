import type { SensorStatus } from '../types'

const STATUS_BADGE: Record<SensorStatus, string> = {
  NORMAL:   'bg-green-500/15 text-green-400 border-green-500/30',
  WARNING:  'bg-amber-500/15 text-amber-400 border-amber-500/30',
  CRITICAL: 'bg-red-500/15   text-red-400   border-red-500/30',
}
const STATUS_DOT: Record<SensorStatus, string> = {
  NORMAL:   'bg-green-500',
  WARNING:  'bg-amber-500',
  CRITICAL: 'bg-red-500',
}
const STATUS_LABEL: Record<SensorStatus, string> = {
  NORMAL: '전체 정상', WARNING: '경고 발생', CRITICAL: '위험 발생',
}

export default function Header({
  overallStatus, analysisCount, connected, equipmentCount,
}: {
  overallStatus: SensorStatus
  analysisCount: number
  connected: boolean
  equipmentCount: number
}) {
  return (
    <header className="bg-[#0d1117] border-b border-[#1f2937] px-5 py-3 flex-shrink-0 z-10">
      <div className="flex items-center justify-between gap-4 flex-wrap">

        {/* Left */}
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-blue-500 to-indigo-600 flex items-center justify-center text-white font-bold text-xs shadow-lg shadow-blue-900/40 flex-shrink-0">
            M
          </div>
          <div>
            <div className="text-[10px] text-slate-500 uppercase tracking-widest leading-none">
              Factory Monitor
            </div>
            <div className="text-sm font-bold text-slate-100 leading-tight">
              설비 모니터링 시스템
              {equipmentCount > 0 && (
                <span className="ml-2 text-[10px] font-normal text-slate-500">
                  {equipmentCount}대 운영 중
                </span>
              )}
            </div>
          </div>
        </div>

        {/* Right */}
        <div className="flex items-center gap-2.5 flex-wrap">
          {/* Overall status */}
          <span
            className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full border text-xs font-semibold ${STATUS_BADGE[overallStatus]}`}
          >
            <span
              className={`w-1.5 h-1.5 rounded-full ${STATUS_DOT[overallStatus]} ${
                overallStatus === 'CRITICAL' ? 'animate-pulse' : ''
              }`}
            />
            {STATUS_LABEL[overallStatus]}
          </span>

          {/* Analysis running count */}
          {analysisCount > 0 && (
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full border border-blue-500/30 bg-blue-500/10 text-blue-400 text-xs font-medium">
              <span className="w-1.5 h-1.5 rounded-full bg-blue-500 animate-pulse" />
              LLM 분석 중 {analysisCount > 1 ? `(${analysisCount})` : ''}
            </span>
          )}

          {/* Connection */}
          <div
            className={`flex items-center gap-1.5 text-[11px] font-medium ${
              connected ? 'text-green-400' : 'text-red-400'
            }`}
          >
            <span
              className={`w-1.5 h-1.5 rounded-full ${
                connected ? 'bg-green-500 animate-pulse' : 'bg-red-500'
              }`}
            />
            {connected ? '연결됨' : '재연결 중…'}
          </div>
        </div>
      </div>
    </header>
  )
}
