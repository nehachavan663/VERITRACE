import { useQuery } from '@tanstack/react-query'

import { fetchLiveness, fetchReadiness } from '@/lib/api'
import type { SystemHealth, SystemState } from '@/types/health'

const SYSTEM_HEALTH_QUERY_KEY = ['system-health'] as const

/** Checks the backend liveness endpoint, then its PostgreSQL readiness endpoint. */
export async function loadSystemHealth(): Promise<SystemHealth> {
  let liveness
  try {
    liveness = await fetchLiveness()
  } catch {
    return { api: 'offline', database: 'unknown' }
  }

  let database: SystemHealth['database'] = 'unknown'
  try {
    const readiness = await fetchReadiness()
    database = readiness.checks.database === 'ok' ? 'connected' : 'unavailable'
  } catch {
    database = 'unknown'
  }

  return {
    api: 'online',
    database,
    service: liveness.service,
    version: liveness.version,
    environment: liveness.environment,
  }
}

export function useSystemHealth() {
  return useQuery({
    queryKey: SYSTEM_HEALTH_QUERY_KEY,
    queryFn: loadSystemHealth,
    refetchInterval: 30_000,
    retry: false,
    staleTime: 0,
  })
}

export function getSystemState(
  health: SystemHealth | undefined,
  isPending: boolean,
): SystemState {
  if (isPending) return 'checking'
  if (!health || health.api === 'offline') return 'offline'
  if (health.database === 'connected') return 'ready'
  if (health.database === 'unavailable') return 'degraded'
  return 'unknown'
}
