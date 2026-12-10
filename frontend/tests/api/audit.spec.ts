import { describe, expect, it } from 'vitest'
import { HttpResponse, http as mswHttp } from 'msw'
import { server } from '../msw/server'
import { listAuditLogs } from '@/api/audit'

function requestParams(value: URLSearchParams | null): URLSearchParams {
  if (!value) throw new Error('未捕获请求参数')
  return value
}

describe('api/audit 筛选', () => {
  it('操作人/动作/资源/请求 ID/时间范围与分页全部透传', async () => {
    let observed: URLSearchParams | null = null

    server.use(
      mswHttp.get('*/api/v1/audit-logs', ({ request }) => {
        observed = new URL(request.url).searchParams
        return HttpResponse.json({
          data: [
            {
              id: 'log-1',
              actor: { id: 'u-1', username: 'organizer01', display_name: '张组织' },
              actor_role: 'organizer',
              action: 'registration.export',
              resource_type: 'event',
              resource_id: 'evt-1',
              summary: '导出活动报名名单',
              detail: { status: 'active', rows: 37 },
              ip: '10.0.0.8',
              request_id: 'req-1',
              created_at: '2026-12-10T09:00:00+08:00',
            },
          ],
          meta: { page: 2, page_size: 50, total: 51, total_pages: 2 },
        })
      }),
    )

    const response = await listAuditLogs({
      q: '张组织',
      actor_id: 'u-1',
      action: 'registration.export',
      resource_type: 'event',
      resource_id: 'evt-1',
      request_id: 'req-1',
      created_from: '2026-12-03T00:00:00+08:00',
      created_to: '2026-12-10T23:59:59+08:00',
      page: 2,
      page_size: 50,
      sort: '-created_at',
    })

    const params = requestParams(observed)
    expect(params.get('q')).toBe('张组织')
    expect(params.get('actor_id')).toBe('u-1')
    expect(params.get('action')).toBe('registration.export')
    expect(params.get('resource_type')).toBe('event')
    expect(params.get('resource_id')).toBe('evt-1')
    expect(params.get('request_id')).toBe('req-1')
    expect(params.get('created_from')).toBe('2026-12-03T00:00:00+08:00')
    expect(params.get('created_to')).toBe('2026-12-10T23:59:59+08:00')
    expect(params.get('page')).toBe('2')
    expect(params.get('page_size')).toBe('50')
    expect(params.get('sort')).toBe('-created_at')
    expect(response.meta.total).toBe(51)
    expect(response.data[0]?.actor_role).toBe('organizer')
  })

  it('无筛选时仅按分页与默认时间倒序查询', async () => {
    let observed: URLSearchParams | null = null

    server.use(
      mswHttp.get('*/api/v1/audit-logs', ({ request }) => {
        observed = new URL(request.url).searchParams
        return HttpResponse.json({
          data: [],
          meta: { page: 1, page_size: 20, total: 0, total_pages: 0 },
        })
      }),
    )

    await listAuditLogs({ page: 1, page_size: 20, sort: '-created_at' })

    const params = requestParams(observed)
    expect(params.get('page')).toBe('1')
    expect(params.get('page_size')).toBe('20')
    expect(params.get('sort')).toBe('-created_at')
    expect(params.has('q')).toBe(false)
    expect(params.has('action')).toBe(false)
  })

  it('非管理员 403 归一为 ApiError', async () => {
    server.use(
      mswHttp.get('*/api/v1/audit-logs', () =>
        HttpResponse.json(
          {
            error: {
              code: 'FORBIDDEN',
              message: '没有权限执行该操作',
              request_id: 'req-403',
            },
          },
          { status: 403, headers: { 'X-Request-Id': 'req-403' } },
        ),
      ),
    )

    await expect(listAuditLogs()).rejects.toMatchObject({
      status: 403,
      code: 'FORBIDDEN',
      requestId: 'req-403',
    })
  })
})
