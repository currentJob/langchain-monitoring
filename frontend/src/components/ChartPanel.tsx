import type { Config, SensorSnapshot } from '../types'
import SensorChart from './SensorChart'

export default function ChartPanel({
  history, config,
}: {
  history: SensorSnapshot[]
  config: Config | null
}) {
  const th = config?.thresholds

  return (
    <div className="grid grid-cols-1 gap-3">
      <SensorChart
        data={history.map(h => ({ value: h.temp,    timestamp: h.timestamp, status: h.temp_s }))}
        title="온도 추이"
        unit="°C"
        warning={th?.temp.warning   ?? 65}
        critical={th?.temp.critical ?? 90}
        domain={[40, 110]}
        baseColor="#60a5fa"
      />
      <SensorChart
        data={history.map(h => ({ value: h.vib,     timestamp: h.timestamp, status: h.vib_s }))}
        title="진동 추이"
        unit="mm/s"
        warning={th?.vib.warning   ?? 6}
        critical={th?.vib.critical ?? 8}
        domain={[0, 10]}
        baseColor="#34d399"
      />
      <SensorChart
        data={history.map(h => ({ value: h.current, timestamp: h.timestamp, status: h.cur_s }))}
        title="전류 추이"
        unit="A"
        warning={th?.current.warning   ?? 40}
        critical={th?.current.critical ?? 50}
        domain={[10, 60]}
        baseColor="#a78bfa"
      />
    </div>
  )
}
