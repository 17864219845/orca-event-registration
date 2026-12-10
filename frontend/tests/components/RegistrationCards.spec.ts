import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ElementPlus from 'element-plus'
import RegistrationCards from '@/components/RegistrationCards.vue'
import type { EventStatus, RegistrationSummary } from '@/types'

const future = new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString()

const registeredRow: RegistrationSummary = {
  id: 'reg-1',
  event_id: 'evt-1',
  user: { id: 'u-1', username: 'li01', display_name: '李参与' },
  status: 'registered',
  registered_at: '2026-12-03T09:01:00+08:00',
  cancelled_at: null,
  checked_in_at: null,
  checked_in_by: null,
}

const checkedInRow: RegistrationSummary = {
  ...registeredRow,
  id: 'reg-2',
  user: { id: 'u-2', username: 'wang02', display_name: '王参与' },
  status: 'checked_in',
  checked_in_at: '2026-12-10T13:52:00+08:00',
  checked_in_by: { id: 'u-admin', username: 'organizer01', display_name: '张组织' },
}

function mountCards(
  options: {
    items?: RegistrationSummary[]
    eventStatus?: EventStatus
    startAt?: string
    isAdmin?: boolean
  } = {},
) {
  return mount(RegistrationCards, {
    props: {
      items: options.items ?? [registeredRow, checkedInRow],
      eventStatus: options.eventStatus ?? 'published',
      startAt: options.startAt ?? future,
      isAdmin: options.isAdmin ?? false,
    },
    global: { plugins: [ElementPlus] },
  })
}

describe('RegistrationCards 名单与签到', () => {
  it('仅 registered 行显示签到按钮，并在点击时抛出对应行', async () => {
    const wrapper = mountCards()

    const buttons = wrapper.findAll('[data-test="check-in-button"]')
    expect(buttons).toHaveLength(1)

    await buttons[0]?.trigger('click')

    expect(wrapper.emitted('check-in')?.[0]?.[0]).toMatchObject({ id: 'reg-1' })
    expect(wrapper.text()).toContain('已签到')
    expect(wrapper.text()).toContain('张组织')
  })

  it('活动结束/取消后不显示签到与管理员取消按钮', () => {
    const finished = mountCards({ eventStatus: 'finished', isAdmin: true })
    expect(finished.findAll('[data-test="check-in-button"]')).toHaveLength(0)
    expect(finished.text()).not.toContain('取消报名')

    const cancelled = mountCards({ eventStatus: 'cancelled', isAdmin: true })
    expect(cancelled.findAll('[data-test="check-in-button"]')).toHaveLength(0)
    expect(cancelled.text()).not.toContain('取消报名')
  })

  it('管理员在活动开始前可取消 registered 报名', async () => {
    const wrapper = mountCards({ isAdmin: true })

    const cancelButton = wrapper.findAll('button').find((item) => item.text().includes('取消报名'))
    expect(cancelButton).toBeDefined()

    await cancelButton?.trigger('click')
    expect(wrapper.emitted('cancel')?.[0]?.[0]).toMatchObject({ id: 'reg-1' })
  })

  it('活动已开始时管理员取消按钮消失，签到按钮仍可用于 published', () => {
    const past = new Date(Date.now() - 60 * 1000).toISOString()
    const wrapper = mountCards({ isAdmin: true, startAt: past })

    expect(wrapper.text()).not.toContain('取消报名')
    expect(wrapper.findAll('[data-test="check-in-button"]')).toHaveLength(1)
  })
})
