/**
 * 报名 store —— 占位壳（T-01）。
 *
 * 由报名模块 worker 填充「我的报名」列表状态、名单页查询分页与统计缓存（05 §4）。
 * 名单页与我的报名数据不共享，避免越权数据混入。
 */
import { defineStore } from 'pinia'
import { getEventStats, listEventRegistrations, listMyRegistrations } from '@/api/registrations'
import type {
  EventStats,
  MyRegistration,
  MyRegistrationListQuery,
  Paginated,
  RegistrationListQuery,
  RegistrationSummary,
} from '@/types'

interface RegistrationState {
  myQuery: MyRegistrationListQuery
  myPage: number
  myPageSize: number
  myItems: MyRegistration[]
  myTotal: number
  eventId: string | null
  eventQuery: RegistrationListQuery
  eventPage: number
  eventPageSize: number
  eventItems: RegistrationSummary[]
  eventTotal: number
  statsCache: Record<string, EventStats>
}

export const useRegistrationStore = defineStore('registration', {
  state: (): RegistrationState => ({
    myQuery: {},
    myPage: 1,
    myPageSize: 20,
    myItems: [],
    myTotal: 0,
    eventId: null,
    eventQuery: {},
    eventPage: 1,
    eventPageSize: 20,
    eventItems: [],
    eventTotal: 0,
    statsCache: {},
  }),

  actions: {
    /** 「我的报名」列表（#27）；名单页状态与本人数据相互独立。 */
    async fetchMyRegistrations(
      query: MyRegistrationListQuery = {},
    ): Promise<Paginated<MyRegistration>> {
      this.myQuery = { ...query }
      this.myPage = query.page ?? 1
      this.myPageSize = query.page_size ?? this.myPageSize
      const response = await listMyRegistrations(this.myQuery)
      this.myItems = response.data
      this.myTotal = response.meta.total
      return response
    },

    /** 进入名单页时绑定活动；切换活动才清空筛选，避免同一活动返回时丢失查询条件。 */
    startEventSession(eventId: string): void {
      if (this.eventId === eventId) return
      this.eventId = eventId
      this.eventQuery = { status: 'active' }
      this.eventPage = 1
      this.eventItems = []
      this.eventTotal = 0
    },

    /** 名单查询（#22）；查询条件与分页均由页面写入，默认由调用方显式传 active。 */
    async fetchEventRegistrations(eventId: string): Promise<Paginated<RegistrationSummary>> {
      if (!eventId) throw new Error('缺少活动 ID')
      const response = await listEventRegistrations(eventId, {
        status: this.eventQuery.status ?? 'active',
        q: this.eventQuery.q,
        sort: this.eventQuery.sort ?? '-registered_at',
        page: this.eventPage,
        page_size: this.eventPageSize,
      })
      this.eventItems = response.data
      this.eventTotal = response.meta.total
      return response
    },

    /** 统计缓存（#21）；`force` 用于签到/取消后刷新。 */
    async fetchEventStats(eventId: string, force = false): Promise<EventStats> {
      if (!force && this.statsCache[eventId]) return this.statsCache[eventId]
      const stats = await getEventStats(eventId)
      this.statsCache = { ...this.statsCache, [eventId]: stats }
      return stats
    },

    invalidateEventStats(eventId: string): void {
      if (!(eventId in this.statsCache)) return
      const next = { ...this.statsCache }
      delete next[eventId]
      this.statsCache = next
    },
  },
})
