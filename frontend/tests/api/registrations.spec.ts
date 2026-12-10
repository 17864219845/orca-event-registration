import { describe, expect, it } from 'vitest'
import { HttpResponse, http as mswHttp } from 'msw'
import { server } from '../msw/server'
import { EXPORT_TIMEOUT } from '@/api/client'
import {
  checkInRegistration,
  exportEventRegistrations,
  getEventStats,
  listEventRegistrations,
} from '@/api/registrations'
import type { RegistrationSummary } from '@/types'

const eventId = 'evt-1'

function requestParams(value: URLSearchParams | null): URLSearchParams {
  if (!value) throw new Error('未捕获请求参数')
  return value
}

const registration: RegistrationSummary = {
  id: 'reg-1',
  event_id: eventId,
  user: { id: 'u-1', username: 'li01', display_name: '李参与' },
  status: 'registered',
  registered_at: '2026-12-03T09:01:00+08:00',
  cancelled_at: null,
  checked_in_at: null,
  checked_in_by: null,
}

const checkedIn: RegistrationSummary = {
  ...registration,
  status: 'checked_in',
  checked_in_at: '2026-12-10T13:52:00+08:00',
  checked_in_by: { id: 'u-admin', username: 'organizer01', display_name: '张组织' },
}

describe('api/registrations 名单与签到', () => {
  it('名单请求携带 status/q/page/page_size/sort', async () => {
    let observed: URLSearchParams | null = null

    server.use(
      mswHttp.get('*/api/v1/events/:eventId/registrations', ({ request }) => {
        observed = new URL(request.url).searchParams
        return HttpResponse.json({
          data: [registration],
          meta: { page: 2, page_size: 50, total: 51, total_pages: 2 },
        })
      }),
    )

    const response = await listEventRegistrations(eventId, {
      status: 'checked_in',
      q: '李',
      page: 2,
      page_size: 50,
      sort: '-registered_at',
    })

    const params = requestParams(observed)
    expect(params.get('status')).toBe('checked_in')
    expect(params.get('q')).toBe('李')
    expect(params.get('page')).toBe('2')
    expect(params.get('page_size')).toBe('50')
    expect(params.get('sort')).toBe('-registered_at')
    expect(response.meta.total).toBe(51)
    expect(response.data).toHaveLength(1)
  })

  it('签到成功时 PATCH 对应报名并返回更新后的行', async () => {
    let method = ''
    let path = ''

    server.use(
      mswHttp.patch('*/api/v1/registrations/:id/check-in', ({ request }) => {
        method = request.method
        path = new URL(request.url).pathname
        return HttpResponse.json({ data: checkedIn })
      }),
    )

    const result = await checkInRegistration(registration.id)

    expect(method).toBe('PATCH')
    expect(path).toBe('/api/v1/registrations/reg-1/check-in')
    expect(result.status).toBe('checked_in')
    expect(result.checked_in_by?.display_name).toBe('张组织')
  })

  it('签到冲突归一为 ApiError，供页面回滚与提示', async () => {
    server.use(
      mswHttp.patch('*/api/v1/registrations/:id/check-in', () =>
        HttpResponse.json(
          {
            error: {
              code: 'REGISTRATION_STATUS_INVALID',
              message: '当前报名状态不允许该操作',
              request_id: 'req-conflict',
            },
          },
          { status: 409, headers: { 'X-Request-Id': 'req-conflict' } },
        ),
      ),
    )

    await expect(checkInRegistration(registration.id)).rejects.toMatchObject({
      status: 409,
      code: 'REGISTRATION_STATUS_INVALID',
      requestId: 'req-conflict',
    })
  })
})

describe('api/registrations 统计与导出', () => {
  it('统计请求返回 EventStats 并保留 attendance_rate=null', async () => {
    server.use(
      mswHttp.get('*/api/v1/events/:eventId/stats', () =>
        HttpResponse.json({
          data: {
            capacity: 80,
            active_count: 37,
            registered_count: 31,
            checked_in_count: 6,
            cancelled_count: 3,
            remaining: 43,
            attendance_rate: null,
          },
        }),
      ),
    )

    const stats = await getEventStats(eventId)

    expect(stats.active_count).toBe(37)
    expect(stats.attendance_rate).toBeNull()
  })

  it('导出同时携带当前 status 与 q，并使用导出超时', async () => {
    let observed: URLSearchParams | null = null

    server.use(
      mswHttp.get('*/api/v1/events/:eventId/registrations/export', ({ request }) => {
        observed = new URL(request.url).searchParams
        return new HttpResponse('\uFEFF序号,用户名', {
          headers: {
            'Content-Type': 'text/csv; charset=utf-8',
            'Content-Disposition': 'attachment; filename="event-evt-1-registrations.csv"',
          },
        })
      }),
    )

    const response = await exportEventRegistrations(eventId, {
      status: 'cancelled',
      q: '王',
    })

    const params = requestParams(observed)
    expect(params.get('status')).toBe('cancelled')
    expect(params.get('q')).toBe('王')
    expect(response.data).toBeInstanceOf(Blob)
    expect(response.config.timeout).toBe(EXPORT_TIMEOUT)
    expect(response.headers['content-disposition']).toContain('event-evt-1-registrations.csv')
  })

  it('导出未传 status 时默认 active，且不携带空关键词', async () => {
    let observed: URLSearchParams | null = null

    server.use(
      mswHttp.get('*/api/v1/events/:eventId/registrations/export', ({ request }) => {
        observed = new URL(request.url).searchParams
        return new HttpResponse('', { headers: { 'Content-Type': 'text/csv' } })
      }),
    )

    await exportEventRegistrations(eventId, { q: '' })

    const params = requestParams(observed)
    expect(params.get('status')).toBe('active')
    expect(params.has('q')).toBe(false)
  })
})
