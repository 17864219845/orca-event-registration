import { isFuture } from './time'
import type { EventStatus, RegistrationStatus } from '@/types'

/**
 * 名单页签到条件（05 §3.6）：仅已发布活动中的 `registered` 记录可签到。
 * 表格与移动端卡片共用，避免两套视图判定漂移。
 */
export function canCheckInRegistration(
  eventStatus: EventStatus | undefined,
  rowStatus: RegistrationStatus,
): boolean {
  return eventStatus === 'published' && rowStatus === 'registered'
}

/**
 * 名单页取消条件（05 §3.6、decisions D9）：仅 admin 可在活动开始前取消 `registered` 记录。
 */
export function canCancelRegistration(
  eventStatus: EventStatus | undefined,
  startAt: string | undefined,
  rowStatus: RegistrationStatus,
  isAdmin: boolean,
): boolean {
  return (
    isAdmin &&
    eventStatus === 'published' &&
    isFuture(startAt) &&
    rowStatus === 'registered'
  )
}
