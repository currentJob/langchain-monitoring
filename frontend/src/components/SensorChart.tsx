import {
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { SensorStatus } from '../types'

interface DataPoint {
  value: number
  timestamp: string
  status: SensorStatus
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const ChartTooltip = ({ active, payload, unit }: any) => {
  if (!active || !payload?.length) return null
  const d = payload[0]
  return (
    <div className="bg-[#1a2235] border border-[#2d3748] rounded-lg px-3 py-2 text-xs shadow-xl">
      <div className="text-slate-400 mb-0.5">{(d.payload as DataPoint).timestamp}</div>
      <div className="text-slate-100 font-mono font-semibold">
        {(d.value as number).toFixed(2)}{' '}
        <span className="font-normal text-slate-400">{unit as string}</span>
      </div>
    </div>
  )
}

export default function SensorChart({
  data, title, unit, warning, critical, domain, baseColor,
}: {
  data: DataPoint[]
  title: string
  unit: string
  warning: number
  critical: number
  domain: [number, number]
  baseColor: string
}) {
  const latest = data[data.length - 1]
  const status = latest?.status ?? 'NORMAL'
  const lineColor =
    status === 'CRITICAL' ? '#ef4444'
    : status === 'WARNING' ? '#f59e0b'
    : baseColor

  return (
    <div className="bg-[#111827] border border-[#1f2937] rounded-xl p-4">
      <div className="flex items-center justify-between mb-2">
        <span className="text-xs font-medium text-slate-400 uppercase tracking-wider">{title}</span>
        {latest && (
          <span className="font-mono text-base font-bold" style={{ color: lineColor }}>
            {latest.value.toFixed(2)}{' '}
            <span className="text-xs font-normal text-slate-500">{unit}</span>
          </span>
        )}
      </div>
      <ResponsiveContainer width="100%" height={120}>
        <LineChart data={data} margin={{ top: 4, right: 6, bottom: 0, left: -24 }}>
          <XAxis
            dataKey="timestamp"
            tick={{ fontSize: 9, fill: '#475569' }}
            interval="preserveStartEnd"
            tickLine={false}
            axisLine={false}
          />
          <YAxis
            domain={domain}
            tick={{ fontSize: 9, fill: '#475569' }}
            tickLine={false}
            axisLine={false}
            width={44}
          />
          <Tooltip content={<ChartTooltip unit={unit} />} />
          <ReferenceLine
            y={warning}
            stroke="#f59e0b"
            strokeDasharray="4 3"
            strokeWidth={1}
            strokeOpacity={0.45}
          />
          <ReferenceLine
            y={critical}
            stroke="#ef4444"
            strokeDasharray="4 3"
            strokeWidth={1}
            strokeOpacity={0.45}
          />
          <Line
            type="monotone"
            dataKey="value"
            stroke={lineColor}
            strokeWidth={1.5}
            dot={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
