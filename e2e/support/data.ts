/**
 * 测试数据工厂：唯一后缀、上海时区时间与活动请求体。
 *
 * 所有测试数据都带唯一后缀，避免重复运行互相污染；不依赖清理接口。
 */
import type { ApiClient } from './api'

export const CSV_HEADER = [
  '序号',
  '用户名',
  '显示名',
  '报名状态',
  '报名时间',
  '签到时间',
  '签到人',
] as const

const SHANGHAI_OFFSET_MS = 8 * 60 * 60 * 1000

export function uniqueSuffix(): string {
  return `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`
}

export function uniqueTitle(prefix: string): string {
  return `${prefix}-${uniqueSuffix()}`
}

/** 上海时区第 daysFromNow 天的 hour:minute，返回真实 UTC Date。 */
export function shanghaiAt(daysFromNow: number, hour: number, minute = 0): Date {
  const shanghaiNow = new Date(Date.now() + SHANGHAI_OFFSET_MS)
  return new Date(
    Date.UTC(
      shanghaiNow.getUTCFullYear(),
      shanghaiNow.getUTCMonth(),
      shanghaiNow.getUTCDate() + daysFromNow,
      hour - 8,
      minute,
      0,
      0,
    ),
  )
}

function pad(value: number): string {
  return String(value).padStart(2, '0')
}

/** 接口入参：2026-12-05T10:00:00+08:00。 */
export function toApiDateTime(date: Date): string {
  const shanghai = new Date(date.getTime() + SHANGHAI_OFFSET_MS)
  return (
    `${shanghai.getUTCFullYear()}-${pad(shanghai.getUTCMonth() + 1)}-${pad(shanghai.getUTCDate())}` +
    `T${pad(shanghai.getUTCHours())}:${pad(shanghai.getUTCMinutes())}:${pad(shanghai.getUTCSeconds())}+08:00`
  )
}

/** Element Plus 日期选择器显示值：2026-12-05 10:00。 */
export function toUiDateTime(date: Date): string {
  const shanghai = new Date(date.getTime() + SHANGHAI_OFFSET_MS)
  return (
    `${shanghai.getUTCFullYear()}-${pad(shanghai.getUTCMonth() + 1)}-${pad(shanghai.getUTCDate())}` +
    ` ${pad(shanghai.getUTCHours())}:${pad(shanghai.getUTCMinutes())}`
  )
}

export function eventWindow(): { start: Date; end: Date; deadline: Date } {
  return {
    start: shanghaiAt(3, 10),
    end: shanghaiAt(3, 12),
    deadline: shanghaiAt(2, 10),
  }
}

export async function firstActiveCategory(api: ApiClient): Promise<{ id: string; name: string }> {
  const categories = await api.listCategories()
  const category = categories.find((item) => item.is_active)
  if (!category) {
    throw new Error(
      '没有可用分类：请先执行 seed（docker compose run --rm seed），' +
        '或通过管理员在“分类管理”中创建至少一个启用分类。',
    )
  }
  return category
}
