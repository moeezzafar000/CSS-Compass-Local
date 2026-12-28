/** M01 API-41. Types mirror backend/app/schemas/activity.py. */
import { apiRequest } from './client'

export type ActivityEvent = 'OPENED' | 'DOWNLOADED'

export interface ActivityRecord {
  id: string
  resource_id: string
  event: ActivityEvent
  at: string
}

/** API-41: 201 with the stored event; 404 when the resource is not published. */
export function recordActivity(resourceId: string, event: ActivityEvent) {
  return apiRequest<ActivityRecord>('POST', '/me/activity', {
    body: { resource_id: resourceId, event },
  })
}
