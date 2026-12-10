/**
 * 活动 API（docs/03 §5.4 #13–#21、#31）。
 *
 * 所有函数只在响应包 `{ data }` 上取 `data`，列表保留 `{ data, meta }` 结构。
 */
import { http } from './client'
import type {
  ApiEnvelope,
  CancelEventRequest,
  CreateEventRequest,
  EventDetail,
  EventListQuery,
  EventStats,
  EventSummary,
  Paginated,
  TransferOrganizerRequest,
  UpdateEventRequest,
} from '@/types'

/** #13 活动列表。 */
export function listEvents(params?: EventListQuery): Promise<Paginated<EventSummary>> {
  return http.get<Paginated<EventSummary>>('/events', { params })
}

/** #14 创建草稿活动。 */
export async function createEvent(payload: CreateEventRequest): Promise<EventDetail> {
  const response = await http.post<ApiEnvelope<EventDetail>>('/events', payload)
  return response.data
}

/** #15 活动详情。 */
export async function getEvent(id: string): Promise<EventDetail> {
  const response = await http.get<ApiEnvelope<EventDetail>>(`/events/${id}`)
  return response.data
}

/** #16 部分更新活动。 */
export async function updateEvent(
  id: string,
  payload: UpdateEventRequest,
): Promise<EventDetail> {
  const response = await http.patch<ApiEnvelope<EventDetail>>(`/events/${id}`, payload)
  return response.data
}

/** #17 删除草稿活动；204 无返回体。 */
export function removeEvent(id: string): Promise<void> {
  return http.delete<void>(`/events/${id}`)
}

/** #18 发布活动。 */
export async function publishEvent(id: string): Promise<EventDetail> {
  const response = await http.post<ApiEnvelope<EventDetail>>(`/events/${id}/publish`)
  return response.data
}

/** #19 取消活动（必填 cancel_reason）。 */
export async function cancelEvent(
  id: string,
  payload: CancelEventRequest,
): Promise<EventDetail> {
  const response = await http.post<ApiEnvelope<EventDetail>>(`/events/${id}/cancel`, payload)
  return response.data
}

/** #20 结束活动。 */
export async function finishEvent(id: string): Promise<EventDetail> {
  const response = await http.post<ApiEnvelope<EventDetail>>(`/events/${id}/finish`)
  return response.data
}

/** #21 活动报名/签到统计。 */
export async function getEventStats(id: string): Promise<EventStats> {
  const response = await http.get<ApiEnvelope<EventStats>>(`/events/${id}/stats`)
  return response.data
}

/** #31 转移活动组织者（admin）。 */
export async function transferEventOrganizer(
  id: string,
  payload: TransferOrganizerRequest,
): Promise<EventDetail> {
  const response = await http.patch<ApiEnvelope<EventDetail>>(
    `/admin/events/${id}/organizer`,
    payload,
  )
  return response.data
}
