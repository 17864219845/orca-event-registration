/**
 * 报名 API（docs/03 §5.5 #22–#27）。
 *
 * 导出返回原始响应以便读取 Content-Disposition（约定见 docs/05 §5.2）。
 * #21 统计按 docs/05 §5.1 归属 `events.ts`，此处仅透传导出，保证名单 store 的导入路径稳定。
 */
import type { AxiosResponse } from 'axios'
import { EXPORT_TIMEOUT, http } from './client'
import type {
  ApiEnvelope,
  MyRegistration,
  MyRegistrationListQuery,
  Paginated,
  RegistrationListQuery,
  RegistrationStatusFilter,
  RegistrationSummary,
} from '@/types'

export { getEventStats } from './events'

/** #24 本人报名活动；新建 201 / 取消后重新激活 200。 */
export async function registerForEvent(eventId: string): Promise<RegistrationSummary> {
  const response = await http.post<ApiEnvelope<RegistrationSummary>>(
    `/events/${eventId}/registrations`,
  )
  return response.data
}

/** #25 取消报名。 */
export async function cancelRegistration(registrationId: string): Promise<RegistrationSummary> {
  const response = await http.post<ApiEnvelope<RegistrationSummary>>(
    `/registrations/${registrationId}/cancel`,
  )
  return response.data
}

/** #26 签到。 */
export async function checkInRegistration(registrationId: string): Promise<RegistrationSummary> {
  const response = await http.patch<ApiEnvelope<RegistrationSummary>>(
    `/registrations/${encodeURIComponent(registrationId)}/check-in`,
  )
  return response.data
}

/** #27 我的报名。 */
export function listMyRegistrations(
  params?: MyRegistrationListQuery,
): Promise<Paginated<MyRegistration>> {
  return http.get<Paginated<MyRegistration>>('/me/registrations', { params })
}

/** #22 活动名单。 */
export async function listEventRegistrations(
  eventId: string,
  params: RegistrationListQuery = {},
): Promise<Paginated<RegistrationSummary>> {
  return http.get<Paginated<RegistrationSummary>>(
    `/events/${encodeURIComponent(eventId)}/registrations`,
    { params },
  )
}

/** #23 导出名单 CSV；`status` 与 `q` 必须与当前名单筛选一致。 */
export async function exportEventRegistrations(
  eventId: string,
  params: { status?: RegistrationStatusFilter; q?: string },
): Promise<AxiosResponse<Blob>> {
  return http.raw<Blob>(`/events/${encodeURIComponent(eventId)}/registrations/export`, {
    params: {
      status: params.status ?? 'active',
      ...(params.q ? { q: params.q } : {}),
    },
    responseType: 'blob',
    timeout: EXPORT_TIMEOUT,
    headers: { Accept: 'text/csv' },
  })
}
