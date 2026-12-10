import dayjs from 'dayjs'
import timezone from 'dayjs/plugin/timezone'
import utc from 'dayjs/plugin/utc'

dayjs.extend(utc)
dayjs.extend(timezone)

/** 统一展示时区（05 §1）。 */
export const APP_TIMEZONE = 'Asia/Shanghai'

/** 展示格式：`YYYY-MM-DD HH:mm`。 */
export const DATE_TIME_FORMAT = 'YYYY-MM-DD HH:mm'

/** 文件名日期戳格式：`YYYYMMDD`。 */
export const DATE_STAMP_FORMAT = 'YYYYMMDD'

/** 空值统一展示为「—」。 */
export const EMPTY_TEXT = '—'

export function formatDateTime(value: string | number | Date | null | undefined): string {
  if (value === null || value === undefined || value === '') return EMPTY_TEXT
  const date = dayjs(value)
  return date.isValid() ? date.tz(APP_TIMEZONE).format(DATE_TIME_FORMAT) : EMPTY_TEXT
}

/** 导出文件名用的 `YYYYMMDD`（Asia/Shanghai）；非法值返回空串。 */
export function formatDateStamp(value: string | number | Date | null | undefined): string {
  if (value === null || value === undefined || value === '') return ''
  const date = dayjs(value)
  return date.isValid() ? date.tz(APP_TIMEZONE).format(DATE_STAMP_FORMAT) : ''
}

/** 提交给后端的 ISO 8601 带 +08:00 偏移（03 §1）。 */
export function toIsoWithOffset(value: string | number | Date): string {
  return dayjs(value).tz(APP_TIMEZONE).format('YYYY-MM-DDTHH:mm:ssZ')
}

export function now(): dayjs.Dayjs {
  return dayjs().tz(APP_TIMEZONE)
}

export function isPast(value: string | null | undefined): boolean {
  if (!value) return false
  const date = dayjs(value)
  return date.isValid() && date.isBefore(dayjs())
}

export function isFuture(value: string | null | undefined): boolean {
  if (!value) return false
  const date = dayjs(value)
  return date.isValid() && date.isAfter(dayjs())
}
