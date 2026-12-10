import { describe, expect, it } from 'vitest'
import { mount, type VueWrapper } from '@vue/test-utils'
import ElementPlus from 'element-plus'
import RegistrationActions from '@/components/RegistrationActions.vue'
import { makeEventDetail } from '../helpers/fixtures'
import { flushAll } from '../helpers/ui'
import type { EventDetail, MyRegistrationSummary } from '@/types'

const registeredMine: MyRegistrationSummary = {
  id: 'r1',
  status: 'registered',
  registered_at: '2026-01-02T09:00:00+08:00',
  cancelled_at: null,
  checked_in_at: null,
  checked_in_by: null,
}

function mountActions(overrides: Partial<EventDetail> = {}): VueWrapper {
  return mount(RegistrationActions, {
    props: { event: makeEventDetail(overrides) },
    global: { plugins: [ElementPlus] },
  })
}

describe('RegistrationActions 报名/取消条件', () => {
  it('已发布且开放报名时允许报名', async () => {
    const wrapper = mountActions()
    await flushAll(1)

    const button = wrapper.get('[data-test="register-button"]')
    expect(button.text()).toContain('报名')
    expect(button.attributes('disabled')).toBeUndefined()
    expect(wrapper.find('[data-test="cancel-button"]').exists()).toBe(false)
  })

  it('名额已满时禁用报名按钮', async () => {
    const wrapper = mountActions({
      registration_open: false,
      registration_closed_reason: 'full',
    })
    await flushAll(1)

    expect(wrapper.get('[data-test="register-button"]').attributes('disabled')).toBeDefined()
  })

  it('报名截止后禁用报名按钮', async () => {
    const wrapper = mountActions({
      registration_open: false,
      registration_closed_reason: 'deadline_passed',
    })
    await flushAll(1)

    expect(wrapper.get('[data-test="register-button"]').attributes('disabled')).toBeDefined()
  })

  it('本人已报名且未开始时显示取消按钮，点击触发 cancel', async () => {
    const wrapper = mountActions({
      is_registered: true,
      my_registration: registeredMine,
    })
    await flushAll(1)

    expect(wrapper.get('[data-test="register-button"]').attributes('disabled')).toBeDefined()
    const cancel = wrapper.get('[data-test="cancel-button"]')
    await cancel.trigger('click')
    expect(wrapper.emitted('cancel')).toHaveLength(1)
  })

  it('活动已开始时不再提供取消入口（W3-S1-01）', async () => {
    const wrapper = mountActions({
      is_registered: true,
      start_at: '2000-01-01T10:00:00+08:00',
      end_at: '2000-01-01T12:00:00+08:00',
      my_registration: registeredMine,
    })
    await flushAll(1)

    expect(wrapper.find('[data-test="cancel-button"]').exists()).toBe(false)
  })

  it('my_registration 为空时取消条件不崩溃且不显示取消按钮', async () => {
    const wrapper = mountActions({ my_registration: null })
    await flushAll(1)

    expect(wrapper.find('[data-test="cancel-button"]').exists()).toBe(false)
    expect(wrapper.get('[data-test="register-button"]').attributes('disabled')).toBeUndefined()
  })

  it('已签到报名不显示取消按钮', async () => {
    const wrapper = mountActions({
      is_registered: true,
      my_registration: {
        ...registeredMine,
        status: 'checked_in',
        checked_in_at: '2026-01-03T09:00:00+08:00',
      },
    })
    await flushAll(1)

    expect(wrapper.find('[data-test="cancel-button"]').exists()).toBe(false)
  })

  it('已取消活动只展示状态，不提供报名按钮', async () => {
    const wrapper = mountActions({ status: 'cancelled', registration_open: false })
    await flushAll(1)

    expect(wrapper.find('[data-test="register-button"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('活动已取消')
  })
})
