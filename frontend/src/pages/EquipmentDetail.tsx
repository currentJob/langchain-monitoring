import type { EquipmentInfo, EquipmentState, SensorSnapshot, SensorStatus } from '../types'
import ChartPanel from '../components/ChartPanel'
import EventLog from '../components/EventLog'
import SensorGrid from '../components/SensorGrid'

const STATUS_BADGE: Record<SensorStatus, string> = {
  NORMAL:   'bg-green-500/15 text-green-400 border-green-500/30',
  WARNING:  'bg-amber-500/15 text-amber-400 border-amber-500/30',
  CRITICAL: 'bg-red-500/15   text-red-400   border-red-500/30',
}
const STATUS_DOT: Record<SensorStatus, string> = {
  NORMAL: 'bg-green-500', WARNING: 'bg-amber-500', CRITICAL: 'bg-red-500',
}
const TYPE_ICON: Record<string, string> = {
  PRESS: '⚙', PUMP: '💧', MOTOR: '⚡', FAN: '🌀',
}

export default function EquipmentDetail({
  info, state, onBack,
}: {
  info: EquipmentInfo
  state: EquipmentState
  onBack: () => void
}) {
  const { sensor, history, events } = state
  const status  = sensor?.status ?? 'NORMAL'
  const running = sensor?.analysis_running ?? false

  return (
    <div className="space-y-4 max-w-[1400px]">
      {/* Back + Equipment header */}
      <div className="flex items-center gap-4 flex-wrap">
        <button
          onClick={onBack}
          className="flex items-center gap-1.5 text-xs text-slate-500 hover:text-slate-300 transition-colors"
        >
          ← 대시보드
        </button>

        <div className="flex items-center gap-3 flex-1">
          <div className="w-9 h-9 rounded-xl bg-[#1f2937] flex items-center justify-center text-lg flex-shrink-0">
            {TYPE_ICON[info.type] ?? '🔧'}
          </div>
          <div>
            <div className="text-base font-bold text-slate-100 leading-tight">{info.id}</div>
            <div className="text-xs text-slate-500">
              {info.name && info.name !== info.id ? info.name : ''}
              {info.location && ` · ${info.location}`}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <span
            className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full border text-xs font-semibold ${STATUS_BADGE[status]}`}
          >
            <span className={`w-1.5 h-1.5 rounded-full ${STATUS_DOT[status]} ${status === 'CRITICAL' ? 'animate-pulse' : ''}`} />
            {status}
          </span>
          {running && (
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full border border-blue-500/30 bg-blue-500/10 text-blue-400 text-xs font-medium">
              <span className="w-1.5 h-1.5 rounded-full bg-blue-500 animate-pulse" />
              LLM 분석 중
            </span>
          )}
        </div>
      </div>

      {/* Sensor cards */}
      <SensorGrid sensor={sensor} config={info.config} />

      {/* Charts + Event log */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <div className="xl:col-span-2">
          <ChartPanel history={history} config={info.config} />
        </div>
        <div>
          <EventLog events={events} />
        </div>
      </div>

      {/* Stats bar */}
      {sensor && (
        <StatsBar
          stats={sensor.stats}
          bufLen={sensor.buf_len}
          bufMax={info.config.buffer_seconds}
          uptime={sensor.uptime}
        />
      )}
    </div>
  )
}

function StatsBar({
  stats, bufLen, bufMax, uptime,
}: {
  stats: SensorSnapshot['stats']
  bufLen: number
  bufMax: number
  uptime: number
}) {
  const h  = Math.floor(uptime / 3600)
  const m  = Math.floor((uptime % 3600) / 60)
  const s  = uptime % 60
  const uptimeStr = `${String(h).padStart(2,'0')}:${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}`

  const items = [
    { label: '가동 시간',  value: uptimeStr,                        color: 'text-slate-200', mono: true },
    { label: '총 수집',    value: stats.readings.toLocaleString(),  color: 'text-slate-200', mono: true },
    { label: 'WARNING',    value: stats.warnings.toLocaleString(),  color: 'text-amber-400', mono: true },
    { label: 'CRITICAL',   value: stats.criticals.toLocaleString(), color: 'text-red-400',   mono: true },
    { label: 'LLM 분석',   value: stats.analyses.toLocaleString(),  color: 'text-blue-400',  mono: true },
    { label: '추세 버퍼',  value: `${bufLen} / ${bufMax}s`,         color: 'text-slate-300', mono: false },
  ] as const

  return (
    <div className="grid grid-cols-3 md:grid-cols-6 gap-3">
      {items.map(({ label, value, color, mono }) => (
        <div key={label} className="bg-[#111827] border border-[#1f2937] rounded-xl px-3 py-2.5">
          <div className="text-[10px] text-slate-500 mb-0.5">{label}</div>
          <div className={`text-sm font-semibold ${color} ${mono ? 'font-mono tabular-nums' : ''}`}>
            {value}
          </div>
        </div>
      ))}
    </div>
  )
}
