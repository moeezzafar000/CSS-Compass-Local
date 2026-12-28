import { apiGet } from './client'

export interface HealthLive {
  status: 'ok'
}

export function getHealthLive(signal?: AbortSignal): Promise<HealthLive> {
  return apiGet<HealthLive>('/health/live', { signal })
}
