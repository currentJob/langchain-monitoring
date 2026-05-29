import type { SensorStatus } from '../types'

const CARD_BORDER: Record<SensorStatus, string> = {
  NORMAL:   'border-[#1f2937]',
  WARNING:  'border-amber-500/40',
  CRITICAL: 'border-red-500/50',
}
const VALUE_COLOR: Record<SensorStatus, string> = {
  NORMAL:   'text-slate-100',
  WARNING:  'text-amber-400',
  CRITICAL: 'text-red-400',
}
const BAR_COLOR: Record<SensorStatus, string> = {
  NORMAL:   'bg-green-500',
  WARNING:  'bg-amber-500',
  CRITICAL: 'bg-red-500',
}
const BADGE: Record<SensorStatus, string> = {
  NORMAL:   'bg-green-500/10 text-green-400',
  WARNING:  'bg-amber-500/10 text-amber-400',
  CRITICAL: 'bg-red-500/10   text-red-400',
}
const LABEL: Record<SensorStatus, string> = {
  NORMAL: '정상', WARNING: '경고', CRITICAL: '위험',
}

interface Props {
  title: string
  value: number | null
  unit: string
  status: SensorStatus
  warning: number
  critical: number
  max: number
  format?: (v: number) => string
}

export default function SensorCard({
  title, value, unit, status, warning, critical, max, format,
}: Props) {
  const display = value !== null
    ? (format ? format(value) : value.toFixed(1))
    : '—'

  const pct      = value !== null ? Math.min(100, (value / max) * 100) : 0
  const warnPct  = Math.min(100, (warning  / max) * 100)
  const critPct  = Math.min(100, (critical / max) * 100)

  return (
    <div
      className={`bg-[#111827] border rounded-xl p-5 transition-all duration-300 ${CARD_BORDER[status]}`}
    >
      <div className="flex items-start justify-between mb-4">
        <div>
          <div className="text-[11px] text-slate-500 uppercase tracking-widest mb-1">{title}</div>
          <div className={`text-3xl font-bold font-mono tabular-nums leading-none ${VALUE_COLOR[status]}`}>
            {display}
            <span className="text-sm font-normal text-slate-500 ml-1.5">{unit}</span>
          </div>
        </div>
        <span className={`text-[11px] font-semibold px-2.5 py-1 rounded-full ${BADGE[status]}`}>
          {LABEL[status]}
        </span>
      </div>

      {/* Progress bar */}
      <div className="relative h-1.5 bg-[#1f2937] rounded-full mb-2">
        <div
          className={`absolute inset-y-0 left-0 rounded-full transition-all duration-500 ${BAR_COLOR[status]}`}
          style={{ width: `${pct}%` }}
        />
        {/* Warning line */}
        <div
          className="absolute top-1/2 -translate-y-1/2 w-px h-3 bg-amber-500/70"
          style={{ left: `${warnPct}%` }}
        />
        {/* Critical line */}
        <div
          className="absolute top-1/2 -translate-y-1/2 w-px h-3 bg-red-500/70"
          style={{ left: `${critPct}%` }}
        />
      </div>

      <div className="flex justify-between text-[10px] text-slate-600">
        <span>0</span>
        <span className="text-amber-700">W {warning}</span>
        <span className="text-red-700">C {critical}</span>
        <span>{max} {unit}</span>
      </div>
    </div>
  )
}
