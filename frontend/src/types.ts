export type SensorStatus = 'NORMAL' | 'WARNING' | 'CRITICAL'

export interface SensorSnapshot {
  type: 'sensor'
  equipment_id: string
  timestamp: string
  temp: number
  vib: number
  current: number
  temp_s: SensorStatus
  vib_s: SensorStatus
  cur_s: SensorStatus
  status: SensorStatus
  buf_len: number
  analysis_running: boolean
  uptime: number
  stats: {
    readings: number
    warnings: number
    criticals: number
    analyses: number
    analysis_errors: number
  }
}

export interface EventEntry {
  id: number
  equipment_id: string
  time: string
  type: string
  message: string
  status?: SensorStatus
  report?: string
}

export interface Config {
  equipment_id: string
  cooldown: number
  sensor_interval: number
  buffer_seconds: number
  thresholds: {
    temp: { warning: number; critical: number }
    vib: { warning: number; critical: number }
    current: { warning: number; critical: number }
  }
}

export interface EquipmentInfo {
  id: string
  name: string
  type: string
  location: string
  config: Config
}

export interface EquipmentState {
  sensor: SensorSnapshot | null
  history: SensorSnapshot[]
  events: EventEntry[]
  interrupt: InterruptValue | null
}

export interface InterruptValue {
  question: string
}

export type Page =
  | { type: 'dashboard' }
  | { type: 'detail'; equipmentId: string }
  | { type: 'chat' }