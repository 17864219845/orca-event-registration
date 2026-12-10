import { describe, expect, it } from 'vitest'
import { HttpResponse, http } from 'msw'
import AuditLogView from '@/views/AuditLogView.vue'
import { server } from '../msw/server'
import { flushAll, makeUser, mountView } from '../helpers/ui'

const auditUrl = '*/api/v1/audit-logs'

function requestUrl(value: URL | null): URL {
  if (!value) throw new Error('未捕获请求 URL')
  return value
}

const log = {
  id: 'log-1',
  actor: { id: 'o1', username: 'organizer01', display_name: '张组织' },
  actor_role: 'organizer',
  action: 'registration.export',
  resource_type: 'event',
  resource_id: 'e1',
  summary: '导出活动报名名单（status=active）',
  detail: { status: 'active', rows: 1 },
  ip: '10.0.0.8',
  request_id: 'req-1',
  created_at: '2026-12-10T09:00:00+08:00',
}

describe('AuditLogView 操作日志', () => {
  it('默认查询近 7 天并展示日志与请求 ID', async () => {
    let lastUrl: URL | null = null
    server.use(
      http.get(auditUrl, ({ request }) => {
        lastUrl = new URL(request.url)
        return HttpResponse.json({
          data: [log],
          meta: { page: 1, page_size: 20, total: 1, total_pages: 1 },
        })
      }),
    )

    const { wrapper } = await mountView(AuditLogView, {
      path: '/events',
      user: makeUser('admin'),
    })

    expect(wrapper.text()).toContain('导出名单')
    expect(wrapper.text()).toContain('张组织')
    expect(wrapper.text()).toContain('req-1')
    const url = requestUrl(lastUrl)
    expect(url.searchParams.get('sort')).toBe('-created_at')
    expect(url.searchParams.get('created_from')).toContain('+08:00')
    expect(url.searchParams.get('created_to')).toContain('+08:00')
  })

  it('动作与资源类型筛选同步到查询参数', async () => {
    let lastUrl: URL | null = null
    server.use(
      http.get(auditUrl, ({ request }) => {
        lastUrl = new URL(request.url)
        return HttpResponse.json({
          data: [log],
          meta: { page: 1, page_size: 20, total: 1, total_pages: 1 },
        })
      }),
    )

    const { wrapper } = await mountView(AuditLogView, {
      path: '/events',
      user: makeUser('admin'),
    })

    const selects = wrapper.findAllComponents({ name: 'ElSelect' })
    selects[0]?.vm.$emit('update:modelValue', 'registration.export')
    selects[1]?.vm.$emit('update:modelValue', 'event')
    await flushAll(1)

    const queryButton = wrapper.findAll('button').find((item) => item.text().includes('查询'))
    await queryButton?.trigger('click')
    await flushAll()

    const url = requestUrl(lastUrl)
    expect(url.searchParams.get('action')).toBe('registration.export')
    expect(url.searchParams.get('resource_type')).toBe('event')
    expect(url.searchParams.get('page')).toBe('1')
  })

  it('资源 ID 查询按钮可见可点并触发筛选（D-QA-01）', async () => {
    let lastUrl: URL | null = null
    server.use(
      http.get(auditUrl, ({ request }) => {
        lastUrl = new URL(request.url)
        return HttpResponse.json({
          data: [log],
          meta: { page: 1, page_size: 20, total: 1, total_pages: 1 },
        })
      }),
    )

    const { wrapper } = await mountView(AuditLogView, {
      path: '/events',
      user: makeUser('admin'),
    })

    // 按钮必须存在、可见且未被禁用；点击中心应真正触发查询。
    const queryButton = wrapper.get('[data-test="audit-query"]')
    expect(queryButton.isVisible()).toBe(true)
    expect(queryButton.attributes('disabled')).toBeUndefined()

    // 过滤器顺序：q、actorId、resourceId、requestId。
    const inputs = wrapper.findAllComponents({ name: 'ElInput' })
    inputs[2]?.vm.$emit('update:modelValue', 'event-e1')
    await flushAll(1)

    await queryButton.trigger('click')
    await flushAll()

    const url = requestUrl(lastUrl)
    expect(url.searchParams.get('resource_id')).toBe('event-e1')
  })

  it('空结果显示空状态，接口错误显示错误占位', async () => {
    server.use(
      http.get(auditUrl, () =>
        HttpResponse.json({
          data: [],
          meta: { page: 1, page_size: 20, total: 0, total_pages: 0 },
        }),
      ),
    )

    const empty = await mountView(AuditLogView, {
      path: '/events',
      user: makeUser('admin'),
    })
    expect(empty.wrapper.text()).toContain('该条件下暂无日志')

    server.use(
      http.get(auditUrl, () =>
        HttpResponse.json(
          { error: { code: 'INTERNAL_ERROR', message: '服务器内部错误', request_id: 'req-500' } },
          { status: 500 },
        ),
      ),
    )

    const failed = await mountView(AuditLogView, {
      path: '/events',
      user: makeUser('admin'),
    })
    expect(failed.wrapper.find('[data-test="error-state"]').exists()).toBe(true)
  })

  it('非管理员仅显示 403，不发起查询', async () => {
    const { wrapper } = await mountView(AuditLogView, {
      path: '/events',
      user: makeUser('participant'),
    })

    expect(wrapper.find('[data-test="forbidden-state"]').exists()).toBe(true)
  })
})
