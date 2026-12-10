import { describe, expect, it } from 'vitest'
import { formatDateTime, toIsoWithOffset } from '@/utils/time'
import { parseFilename } from '@/utils/csv'

describe('utils/time', () => {
  it('按 Asia/Shanghai 格式化时间', () => {
    expect(formatDateTime('2026-12-05T19:30:00+08:00')).toBe('2026-12-05 19:30')
    expect(formatDateTime('2026-12-05T11:30:00Z')).toBe('2026-12-05 19:30')
  })

  it('空值展示为 —', () => {
    expect(formatDateTime(null)).toBe('—')
    expect(formatDateTime(undefined)).toBe('—')
  })

  it('提交时间带 +08:00 偏移', () => {
    expect(toIsoWithOffset('2026-12-05T11:30:00Z')).toBe('2026-12-05T19:30:00+08:00')
  })
})

describe('utils/csv', () => {
  it('解析 Content-Disposition 文件名', () => {
    expect(parseFilename('attachment; filename="event-1-registrations-20261210.csv"')).toBe(
      'event-1-registrations-20261210.csv',
    )
    expect(parseFilename('attachment; filename=plain.csv')).toBe('plain.csv')
    expect(parseFilename(null)).toBeNull()
  })

  it('优先解析 RFC 5987 filename*', () => {
    expect(
      parseFilename("attachment; filename*=UTF-8''%E6%B4%BB%E5%8A%A8%E5%90%8D%E5%8D%95.csv"),
    ).toBe('活动名单.csv')
  })
})
