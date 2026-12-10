import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import RegistrationStatsCards from '@/components/RegistrationStatsCards.vue'

describe('RegistrationStatsCards', () => {
  it('展示容量/有效报名/签到与取消统计', () => {
    const wrapper = mount(RegistrationStatsCards, {
      props: {
        stats: {
          capacity: 80,
          active_count: 37,
          registered_count: 31,
          checked_in_count: 6,
          cancelled_count: 3,
          remaining: 43,
          attendance_rate: 0.162,
        },
      },
    })

    expect(wrapper.text()).toContain('容量')
    expect(wrapper.text()).toContain('80')
    expect(wrapper.text()).toContain('剩余 43')
    expect(wrapper.text()).toContain('有效报名')
    expect(wrapper.text()).toContain('37')
    expect(wrapper.text()).toContain('6')
    expect(wrapper.text()).toContain('3')
    expect(wrapper.text()).toContain('16.2%')
  })

  it('attendance_rate=null 时显示「—」并提示不适用', () => {
    const wrapper = mount(RegistrationStatsCards, {
      props: {
        stats: {
          capacity: 10,
          active_count: 0,
          registered_count: 0,
          checked_in_count: 0,
          cancelled_count: 2,
          remaining: 10,
          attendance_rate: null,
        },
        eventCancelled: true,
      },
    })

    expect(wrapper.text()).toContain('签到率')
    expect(wrapper.text()).toContain('—')
    expect(wrapper.text()).toContain('不适用（活动已取消）')
    expect(wrapper.text()).not.toContain('0.0%')
  })
})
