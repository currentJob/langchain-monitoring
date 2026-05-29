import type { EquipmentInfo, EquipmentState, SensorStatus } from '../types'

const CARD_BORDER: Record<SensorStatus, string> = {
  NORMAL:   'border-[#1f2937] hover:border-[#374151]',
  WARNING:  'border-amber-500/30 hover:border-amber-500/50',
  CRITICAL: 'border-red-500/40  hover:border-red-500/60',
}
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
  NORMAL: '정상', WARNING: '경고', CRITICAL: '위험',
}
const VALUE_COLOR: Record<SensorStatus, string> = {
  NORMAL: 'text-slate-300', WARNING: 'text-amber-400', CRITICAL: 'text-red-400',
}

interface SensorRowProps {
  label: string
  value: number | null
  unit: string
  status: SensorStatus
  fmt?: (v: number) => string
}

function SensorRow({ label, value, unit, status, fmt }: SensorRowProps) {
  const display = value !== null ? (fmt ? fmt(value) : value.toFixed(1)) : '—'
  return (
    <div className="flex items-center justify-between">
      <span className="text-[11px] text-slate-500">{label}</span>
      <span className={`text-xs font-mono font-semibold tabular-nums ${VALUE_COLOR[status]}`}>
        {display} <span className="text-slate-600 font-normal">{unit}</span>
      </span>
    </div>
  )
}

export default function EquipmentCard({
  info, state, onClick,
}: {
  info: EquipmentInfo
  state: EquipmentState
  onClick: () => void
}) {
  const sensor  = state.sensor
  const status  = sensor?.status ?? 'NORMAL'
  const running = sensor?.analysis_running ?? false

  return (
    <button
      onClick={onClick}
      className={`w-full text-left bg-[#111827] border rounded-xl p-5 transition-all duration-200 cursor-pointer group ${CARD_BORDER[status]}`}
    >
      {/* Header row */}
      <div className="flex items-start justify-between mb-3">
        <span
          className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[11px] font-semibold ${STATUS_BADGE[status]}`}
        >
          <span
            className={`w-1.5 h-1.5 rounded-full ${STATUS_DOT[status]} ${
              status === 'CRITICAL' ? 'animate-pulse' : ''
            }`}
          />
          {STATUS_LABEL[status]}
        </span>

        {running && (
          <span className="inline-flex items-center gap-1.5 text-[10px] text-blue-400">
            <span className="w-1.5 h-1.5 rounded-full bg-blue-500 animate-pulse" />
            분석 중
          </span>
        )}
      </div>

      {/* Equipment info */}
      <div className="mb-4">
        <div className="text-sm font-bold text-slate-100 leading-tight">{info.id}</div>
        <div className="text-[11px] text-slate-500 leading-tight mt-0.5">
          {info.name && info.name !== info.id ? info.name : info.type || '—'}
          {info.location && (
            <> · <span className="text-slate-600">{info.location}</span></>
          )}
        </div>
      </div>

      {/* Sensor values */}
      <div className="space-y-1.5 mb-4">
        <SensorRow
          label="TEMP"
          value={sensor?.temp ?? null}
          unit="°C"
          status={(sensor?.temp_s ?? 'NORMAL') as SensorStatus}
        />
        <SensorRow
          label="VIB"
          value={sensor?.vib ?? null}
          unit="mm/s"
          status={(sensor?.vib_s ?? 'NORMAL') as SensorStatus}
          fmt={(v) => v.toFixed(2)}
        />
        <SensorRow
          label="CUR"
          value={sensor?.current ?? null}
          unit="A"
          status={(sensor?.cur_s ?? 'NORMAL') as SensorStatus}
        />
      </div>

      {/* Footer */}
      <div className="flex items-center justify-between border-t border-[#1f2937] pt-3">
        <span className="text-[10px] text-slate-600">
          {sensor ? `${sensor.timestamp} · BUF ${sensor.buf_len}s` : '데이터 없음'}
        </span>
        <span className="text-[11px] text-blue-400 group-hover:text-blue-300 transition-colors font-medium">
          상세 보기 →
        </span>
      </div>
    </button>
  )
}
