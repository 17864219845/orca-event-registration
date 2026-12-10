import { describe, expect, it } from 'vitest'
import { HttpResponse, http } from 'msw'
import EventManageView from '@/views/EventManageView.vue'
import { server } from '../msw/server'
import { makeEventSummary, makePageMeta } from '../helpers/fixtures'
import { makeUser, mountView } from '../helpers/ui'

const summaries = [
  makeEventSummary({ id: 'e1', title: '草稿活动', status: 'draft' }),
  makeEventSummary({ id: 'e2', title: '已发布活动', status: 'published' }),
  makeEventSummary({
    id: 'e3',
    title: '已结束活动',
    status: 'finished',
    start_at: '2020-01-01T10:00:00+08:00',
    end_at: '2020-01-01T12:00:00+08:00',
  }),
]

function eventsHandler(onRequest?: (url: URL) => void) {
  return http.get('*/api/v1/events', ({ request }) => {
    onRequest?.(new URL(request.url))
    return HttpResponse.json({ data: summaries, meta: makePageMeta(summaries.length) })
  })
}

describe('EventManageView 活动管理', () => {
  it('organizer 固定 mine=true，并按状态展示操作按钮', async () => {
    const captured: { url: URL | null } = { url: null }
    server.use(eventsHandler((url) => (captured.url = url)))

    const { wrapper } = await mountView(EventManageView, {
      path: '/manage/events',
      user: makeUser('organizer'),
    })

    expect(captured.url).not.toBeNull()
    expect(captured.url?.searchParams.get('mine')).toBe('true')

    expect(wrapper.text()).toContain('草稿活动')
    expect(wrapper.text()).toContain('发布')
    expect(wrapper.text()).toContain('删除')
    expect(wrapper.text()).toContain('取消')
    expect(wrapper.text()).toContain('结束')
    expect(wrapper.text()).toContain('查看')
    expect(wrapper.text()).toContain('名单')
    expect(wrapper.text()).not.toContain('转移组织者')
  })

  it('结束时间未到时禁用「结束」按钮', async () => {
    server.use(eventsHandler())

    const { wrapper } = await mountView(EventManageView, {
      path: '/manage/events',
      user: makeUser('organizer'),
    })

    expect(wrapper.get('[data-test="finish-button"]').attributes('disabled')).toBeDefined()
  })

  it('admin 默认查看全部并显示转移组织者入口', async () => {
    const captured: { url: URL | null } = { url: null }
    server.use(eventsHandler((url) => (captured.url = url)))

    const { wrapper } = await mountView(EventManageView, {
      path: '/manage/events',
      user: makeUser('admin'),
    })

    expect(captured.url?.searchParams.get('mine')).toBeNull()
    expect(wrapper.text()).toContain('转移组织者')
    expect(wrapper.text()).toContain('新建活动')
  })

  it('状态 Tab 切换后携带 status 参数重新请求', async () => {
    const captured: { url: URL | null } = { url: null }
    server.use(eventsHandler((url) => (captured.url = url)))

    const { wrapper } = await mountView(EventManageView, {
      path: '/manage/events',
      user: makeUser('organizer'),
    })

    const draftTab = wrapper.get('[data-test="status-tab-draft"] input')
    await draftTab.setValue(true)
    await draftTab.trigger('change')

    expect(captured.url?.searchParams.get('status')).toBe('draft')
  })
})
