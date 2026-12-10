import { describe, expect, it } from 'vitest'
import { HttpResponse, http } from 'msw'
import RegistrationManageView from '@/views/RegistrationManageView.vue'
import { server } from '../msw/server'
import { makeEventDetail, makePageMeta, makeRegistration } from '../helpers/fixtures'
import { flushAll, makeUser, mountView } from '../helpers/ui'

const detailUrl = '*/api/v1/events/:id'
const listUrl = '*/api/v1/events/:id/registrations'
const statsUrl = '*/api/v1/events/:id/stats'

function requestUrl(value: URL | null): URL {
  if (!value) throw new Error('未捕获请求 URL')
  return value
}

function statsBody(overrides: Record<string, unknown> = {}) {
  return {
    data: {
      capacity: 20,
      active_count: 1,
      registered_count: 1,
      checked_in_count: 0,
      cancelled_count: 0,
      remaining: 19,
      attendance_rate: 0,
      ...overrides,
    },
  }
}

function commonHandlers(
  options: {
    onList?: (url: URL) => void
    onStats?: () => void
    rows?: ReturnType<typeof makeRegistration>[]
  } = {},
) {
  return [
    http.get(detailUrl, () => HttpResponse.json({ data: makeEventDetail() })),
    http.get(statsUrl, () => {
      options.onStats?.()
      return HttpResponse.json(statsBody())
    }),
    http.get(listUrl, ({ request }) => {
      options.onList?.(new URL(request.url))
      return HttpResponse.json({
        data: options.rows ?? [makeRegistration()],
        meta: makePageMeta(1),
      })
    }),
  ]
}

describe('RegistrationManageView 名单与签到', () => {
  it('首次加载默认 active 筛选，展示统计与名单', async () => {
    let lastUrl: URL | null = null
    server.use(...commonHandlers({ onList: (url) => (lastUrl = url) }))

    const { wrapper } = await mountView(RegistrationManageView, {
      path: '/manage/events/e1/registrations',
      user: makeUser('organizer'),
    })

    expect(wrapper.text()).toContain('安全培训')
    expect(wrapper.text()).toContain('李参与')
    expect(wrapper.text()).toContain('有效报名')
    expect(wrapper.text()).toContain('签到率')
    const url = requestUrl(lastUrl)
    expect(url.searchParams.get('status')).toBe('active')
    expect(url.searchParams.get('page')).toBe('1')
    expect(url.searchParams.get('sort')).toBe('-registered_at')
  })

  it('切换报名状态后立即按新筛选回到第 1 页', async () => {
    let lastUrl: URL | null = null
    server.use(...commonHandlers({ onList: (url) => (lastUrl = url) }))

    const { wrapper } = await mountView(RegistrationManageView, {
      path: '/manage/events/e1/registrations',
      user: makeUser('organizer'),
    })

    const statusSelect = wrapper.findAllComponents({ name: 'ElSelect' })[0]
    statusSelect.vm.$emit('update:modelValue', 'checked_in')
    statusSelect.vm.$emit('change', 'checked_in')
    await flushAll()

    const url = requestUrl(lastUrl)
    expect(url.searchParams.get('status')).toBe('checked_in')
    expect(url.searchParams.get('page')).toBe('1')
    expect(wrapper.text()).toContain('导出范围：已签到')
  })

  it('行内签到调用 #26 并刷新统计', async () => {
    let checkInCalls = 0
    let statsCalls = 0
    const checkedIn = makeRegistration({
      id: 'r1',
      status: 'checked_in',
      checked_in_at: '2026-01-03T09:00:00+08:00',
      checked_in_by: { id: 'o1', username: 'organizer01', display_name: '张组织' },
    })

    server.use(
      ...commonHandlers({ onStats: () => (statsCalls += 1) }),
      http.patch('*/api/v1/registrations/:id/check-in', () => {
        checkInCalls += 1
        return HttpResponse.json({ data: checkedIn })
      }),
    )

    const { wrapper } = await mountView(RegistrationManageView, {
      path: '/manage/events/e1/registrations',
      user: makeUser('organizer'),
    })

    expect(statsCalls).toBe(1)
    await wrapper.get('[data-test="check-in-button"]').trigger('click')
    await flushAll()

    expect(checkInCalls).toBe(1)
    expect(statsCalls).toBeGreaterThanOrEqual(2)
    expect(wrapper.text()).toContain('已签到')
    expect(wrapper.text()).toContain('张组织')
  })
})
