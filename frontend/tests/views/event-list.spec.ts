import { describe, expect, it } from 'vitest'
import { HttpResponse, http } from 'msw'
import EventListView from '@/views/EventListView.vue'
import { server } from '../msw/server'
import { makeEventSummary, makePageMeta } from '../helpers/fixtures'
import { flushAll, makeUser, mountView } from '../helpers/ui'

const category = {
  id: 'c1',
  name: '培训',
  description: null,
  sort_order: 0,
  is_active: true,
  created_at: '2026-01-01T00:00:00+08:00',
  updated_at: '2026-01-01T00:00:00+08:00',
}

function categoryHandler() {
  return http.get('*/api/v1/categories', () =>
    HttpResponse.json({ data: [category], meta: makePageMeta(1) }),
  )
}

describe('EventListView 活动列表', () => {
  it('展示活动卡片、管理入口，并按分页参数请求列表', async () => {
    const captured: { url: URL | null } = { url: null }
    server.use(
      http.get('*/api/v1/events', ({ request }) => {
        captured.url = new URL(request.url)
        return HttpResponse.json({
          data: [
            makeEventSummary({ id: 'e1', title: '安全培训' }),
            makeEventSummary({ id: 'e2', title: '消防演练', active_count: 20 }),
          ],
          meta: makePageMeta(2),
        })
      }),
      categoryHandler(),
    )

    const { wrapper } = await mountView(EventListView, {
      path: '/events',
      user: makeUser('organizer'),
    })

    expect(wrapper.findAll('[data-test="event-card"]')).toHaveLength(2)
    expect(wrapper.text()).toContain('安全培训')
    expect(wrapper.text()).toContain('消防演练')
    expect(wrapper.text()).toContain('管理')
    expect(wrapper.text()).toContain('新建活动')

    expect(captured.url).not.toBeNull()
    expect(captured.url?.searchParams.get('page')).toBe('1')
    expect(captured.url?.searchParams.get('page_size')).toBe('20')
    expect(captured.url?.searchParams.get('sort')).toBe('start_at')
  })

  it('关键词查询回到第 1 页并携带 q 参数', async () => {
    const captured: { url: URL | null } = { url: null }
    server.use(
      http.get('*/api/v1/events', ({ request }) => {
        captured.url = new URL(request.url)
        return HttpResponse.json({ data: [], meta: makePageMeta(0) })
      }),
      categoryHandler(),
    )

    const { wrapper } = await mountView(EventListView, {
      path: '/events',
      user: makeUser('participant'),
    })

    await wrapper.get('input[placeholder="搜索活动标题"]').setValue('消防')
    const searchButton = wrapper
      .findAll('button')
      .find((button) => button.text().trim() === '查询')
    expect(searchButton).toBeDefined()
    await searchButton?.trigger('click')
    await flushAll()

    expect(captured.url?.searchParams.get('q')).toBe('消防')
    expect(captured.url?.searchParams.get('page')).toBe('1')
  })

  it('参与者不显示管理入口与新建活动', async () => {
    server.use(
      http.get('*/api/v1/events', () =>
        HttpResponse.json({
          data: [makeEventSummary({ id: 'e1', title: '安全培训' })],
          meta: makePageMeta(1),
        }),
      ),
      categoryHandler(),
    )

    const { wrapper } = await mountView(EventListView, {
      path: '/events',
      user: makeUser('participant'),
    })

    expect(wrapper.text()).not.toContain('新建活动')
    expect(wrapper.text()).not.toContain('管理')
  })

  it('无符合条件活动时展示空态与重置按钮', async () => {
    server.use(
      http.get('*/api/v1/events', () =>
        HttpResponse.json({ data: [], meta: makePageMeta(0) }),
      ),
      categoryHandler(),
    )

    const { wrapper } = await mountView(EventListView, {
      path: '/events',
      user: makeUser('participant'),
    })

    expect(wrapper.find('[data-test="empty-state"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('暂无活动，试试调整筛选')
    expect(wrapper.text()).toContain('重置筛选')
  })

  it('列表加载失败时展示错误态与 request_id', async () => {
    server.use(
      http.get('*/api/v1/events', () =>
        HttpResponse.json(
          {
            error: {
              code: 'INTERNAL_ERROR',
              message: '服务器内部错误',
              request_id: 'req-500',
            },
          },
          { status: 500 },
        ),
      ),
    )

    const { wrapper } = await mountView(EventListView, {
      path: '/events',
      user: makeUser('participant'),
    })

    expect(wrapper.find('[data-test="error-state"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('req-500')
  })
})
