export interface LivenessResponse {
  status: 'ok'
  service: string
  version: string
  environment: string
}

export interface ReadinessResponse {
  status: 'ready' | 'not_ready'
  service: string
  checks: {
    database: 'ok' | 'unavailable'
  }
}

export interface SystemHealth {
  api: 'online' | 'offline'
  database: 'connected' | 'unavailable' | 'unknown'
  service?: string
  version?: string
  environment?: string
}

export type SystemState = 'checking' | 'offline' | 'degraded' | 'ready' | 'unknown'
