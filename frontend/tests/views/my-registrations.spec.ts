import { describe, expect, it, vi } from 'vitest'
import { HttpResponse, http } from 'msw'
import { ElMessageBox } from 'element-plus'
import MyRegistrationsView from '@/views/MyRegistrationsView.vue'
import { server } from '../msw/server'
import { makeMyRegistration, makePageMeta } from '../helpers/fixtures'
import { flushAll, makeUser, mountView } from '../helpers/ui'

const mine = [
  makeMyRegistration({ id: 'r1', status: 'registered' }),
  makeMyRegistration({
    id: 'r2',
    status: 'checked_in',
    checked_in_at: '2026-01-03T09:00:00+08:00',
    event: {
      id: 'e2',
      title: '已签到活动',
      status: 'published',
      start_at: '2999-01-01T10:00:00+08:00',
      end_at: '2999-01-01T12:00:00+08:00',
      location: '总部大楼',
      cancel_reason: null,
    },
  }),
  makeMyRegistration({
    id: 'r3',
    status: 'registered',
    event: {
      id: 'e3',
      title: '已取消活动',
      status: 'cancelled',
      start_at: '2999-01-01T10:00:00+08:00',
      end_at: '2999-01-01T12:00:00+08:00',
      location: '总部大楼',
      cancel_reason: '场地临时检修',
    },
  }),
]

function mineHandler(onRequest?: (url: URL) => void) {
  return http.get('*/api/v1/me/registrations', ({ request }) => {
    onRequest?.(new URL(request.url))
    return HttpResponse.json({ data: mine, meta: makePageMeta(mine.length) })
  })
}

describe('MyRegistrationsView 我的报名', () => {
  it('展示报名列表、活动取消原因，并只对可取消记录显示取消按钮', async () => {
    const captured: { url: URL | null } = { url: null }
    server.use(mineHandler((url) => (captured.url = url)))

    const { wrapper } = await mountView(MyRegistrationsView, {
      path: '/my/registrations',
      user: makeUser('participant'),
    })

    expect(wrapper.text()).toContain('已签到活动')
    expect(wrapper.text()).toContain('已取消活动')
    expect(wrapper.text()).toContain('场地临时检修')
    expect(wrapper.findAll('[data-test="cancel-registration"]')).toHaveLength(1)
    expect(captured.url?.searchParams.get('sort')).toBe('-registered_at')
  })

  it('取消报名二次确认后调用取消接口并刷新列表', async () => {
    let cancelCalls = 0
    let listCalls = 0
    server.use(
      mineHandler(() => (listCalls += 1)),
      http.post('*/api/v1/registrations/:id/cancel', () => {
        cancelCalls += 1
        return HttpResponse.json({ data: { id: 'r1', status: 'cancelled' } })
      }),
    )
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as never)

    const { wrapper } = await mountView(MyRegistrationsView, {
      path: '/my/registrations',
      user: makeUser('participant'),
    })

    await wrapper.get('[data-test="cancel-registration"]').trigger('click')
    await flushAll()

    expect(cancelCalls).toBe(1)
    expect(listCalls).toBe(2)
  })

  it('按报名状态筛选时携带 status 参数并回到第 1 页', async () => {
    const captured: { url: URL | null } = { url: null }
    server.use(mineHandler((url) => (captured.url = url)))

    const { wrapper } = await mountView(MyRegistrationsView, {
      path: '/my/registrations',
      user: makeUser('participant'),
    })

    const statusSelect = wrapper.findAllComponents({ name: 'ElSelect' })[0]
    statusSelect.vm.$emit('update:modelValue', 'checked_in')
    statusSelect.vm.$emit('change', 'checked_in')
    await flushAll()

    expect(captured.url?.searchParams.get('status')).toBe('checked_in')
    expect(captured.url?.searchParams.get('page')).toBe('1')
  })
})
