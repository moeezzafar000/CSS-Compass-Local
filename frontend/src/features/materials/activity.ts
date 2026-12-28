/**
 * M01 API-41 `POST /me/activity`. The material page calls this once per visit (OPENED) and on
 * each download click (DOWNLOADED). It is fire-and-forget: a failed record must never get in
 * the way of reading, so errors are dropped here.
 */
import { recordActivity as postActivity, type ActivityEvent } from '@/api/activity'

export type { ActivityEvent }

export function recordActivity(resourceId: string, event: ActivityEvent): void {
  postActivity(resourceId, event).catch(() => undefined)
}
