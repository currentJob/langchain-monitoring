import type { Config, SensorSnapshot, SensorStatus } from '../types'
import SensorCard from './SensorCard'

export default function SensorGrid({
  sensor, config,
}: {
  sensor: SensorSnapshot | null
  config: Config | null
}) {
  const th = config?.thresholds
  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
      <SensorCard
        title="온도"
        value={sensor?.temp ?? null}
        unit="°C"
        status={(sensor?.temp_s ?? 'NORMAL') as SensorStatus}
        warning={th?.temp.warning ?? 65}
        critical={th?.temp.critical ?? 90}
        max={110}
      />
      <SensorCard
        title="진동"
        value={sensor?.vib ?? null}
        unit="mm/s"
        status={(sensor?.vib_s ?? 'NORMAL') as SensorStatus}
        warning={th?.vib.warning ?? 6}
        critical={th?.vib.critical ?? 8}
        max={10}
        format={(v) => v.toFixed(2)}
      />
      <SensorCard
        title="전류"
        value={sensor?.current ?? null}
        unit="A"
        status={(sensor?.cur_s ?? 'NORMAL') as SensorStatus}
        warning={th?.current.warning ?? 40}
        critical={th?.current.critical ?? 50}
        max={60}
      />
    </div>
  )
}
