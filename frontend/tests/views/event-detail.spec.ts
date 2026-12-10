import { describe, expect, it, vi } from 'vitest'
import { HttpResponse, http } from 'msw'
import { ElMessageBox } from 'element-plus'
import EventDetailView from '@/views/EventDetailView.vue'
import { server } from '../msw/server'
import { makeEventDetail } from '../helpers/fixtures'
import { flushAll, makeUser, mountView } from '../helpers/ui'

const detailUrl = '*/api/v1/events/:id'
const registerUrl = '*/api/v1/events/:id/registrations'

describe('EventDetailView 活动详情与报名', () => {
  it('参与者查看详情并可报名，成功后重新加载详情', async () => {
    let detailCalls = 0
    let registerCalls = 0
    server.use(
      http.get(detailUrl, () => {
        detailCalls += 1
        return HttpResponse.json({ data: makeEventDetail() })
      }),
      http.post(registerUrl, () => {
        registerCalls += 1
        return HttpResponse.json({ data: { id: 'r1', status: 'registered' } }, { status: 201 })
      }),
    )
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as never)

    const { wrapper } = await mountView(EventDetailView, {
      path: '/events/e1',
      user: makeUser('participant'),
    })

    expect(wrapper.text()).toContain('安全培训')
    expect(wrapper.text()).toContain('张组织')
    expect(wrapper.text()).toContain('5 / 20')

    const registerButton = wrapper.get('[data-test="register-button"]')
    expect(registerButton.attributes('disabled')).toBeUndefined()
    await registerButton.trigger('click')
    await flushAll()

    expect(registerCalls).toBe(1)
    expect(detailCalls).toBe(2)
  })

  it('本人已报名且活动未开始时展示取消按钮，取消后调用取消接口', async () => {
    let cancelCalls = 0
    server.use(
      http.get(detailUrl, () =>
        HttpResponse.json({
          data: makeEventDetail({
            is_registered: true,
            my_registration: {
              id: 'r1',
              status: 'registered',
              registered_at: '2026-01-02T09:00:00+08:00',
              cancelled_at: null,
              checked_in_at: null,
              checked_in_by: null,
            },
          }),
        }),
      ),
      http.post('*/api/v1/registrations/:id/cancel', () => {
        cancelCalls += 1
        return HttpResponse.json({ data: { id: 'r1', status: 'cancelled' } })
      }),
    )
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as never)

    const { wrapper } = await mountView(EventDetailView, {
      path: '/events/e1',
      user: makeUser('participant'),
    })

    const cancelButton = wrapper.get('[data-test="cancel-button"]')
    await cancelButton.trigger('click')
    await flushAll()

    expect(cancelCalls).toBe(1)
  })

  it('活动组织者额外看到编辑与名单入口，参与者不显示', async () => {
    server.use(
      http.get(detailUrl, () => HttpResponse.json({ data: makeEventDetail() })),
    )

    const organizer = await mountView(EventDetailView, {
      path: '/events/e1',
      user: makeUser('organizer'),
    })
    expect(organizer.wrapper.text()).toContain('编辑活动')
    expect(organizer.wrapper.text()).toContain('名单与签到')

    const participant = await mountView(EventDetailView, {
      path: '/events/e1',
      user: makeUser('participant'),
    })
    expect(participant.wrapper.text()).not.toContain('编辑活动')
    expect(participant.wrapper.text()).not.toContain('名单与签到')
  })

  it('无权限查看时展示 403 占位', async () => {
    server.use(
      http.get(detailUrl, () =>
        HttpResponse.json(
          { error: { code: 'FORBIDDEN', message: '无权限', request_id: 'req-403' } },
          { status: 403 },
        ),
      ),
    )

    const { wrapper } = await mountView(EventDetailView, {
      path: '/events/e1',
      user: makeUser('participant'),
    })

    expect(wrapper.find('[data-test="forbidden-state"]').exists()).toBe(true)
  })

  it('已取消活动展示 cancel_reason 且不提供报名按钮', async () => {
    server.use(
      http.get(detailUrl, () =>
        HttpResponse.json({
          data: makeEventDetail({
            status: 'cancelled',
            registration_open: false,
            registration_closed_reason: 'not_published',
            cancelled_at: '2026-01-05T10:00:00+08:00',
            cancel_reason: '场地临时检修',
          }),
        }),
      ),
    )

    const { wrapper } = await mountView(EventDetailView, {
      path: '/events/e1',
      user: makeUser('participant'),
    })

    expect(wrapper.text()).toContain('场地临时检修')
    expect(wrapper.find('[data-test="register-button"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('活动已取消')
  })

  it('已签到记录不显示取消按钮', async () => {
    server.use(
      http.get(detailUrl, () =>
        HttpResponse.json({
          data: makeEventDetail({
            is_registered: true,
            my_registration: {
              id: 'r1',
              status: 'checked_in',
              registered_at: '2026-01-02T09:00:00+08:00',
              cancelled_at: null,
              checked_in_at: '2026-01-03T09:00:00+08:00',
              checked_in_by: {
                id: 'o1',
                username: 'organizer01',
                display_name: '张组织',
              },
            },
          }),
        }),
      ),
    )

    const { wrapper } = await mountView(EventDetailView, {
      path: '/events/e1',
      user: makeUser('participant'),
    })

    expect(wrapper.find('[data-test="cancel-button"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('张组织')
  })
})
