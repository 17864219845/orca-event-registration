/**
 * 活动 store（05 §4）。
 *
 * 持有列表查询条件、分页、最近一次列表数据与详情缓存；页面卸载后筛选条件可保留。
 * `$reset()` 由 `resetSession()` 调用，避免账号切换后残留数据。
 */
import { defineStore } from 'pinia'
import { getEvent, listEvents } from '@/api/events'
import type {
  EventDetail,
  EventListQuery,
  EventSummary,
  Paginated,
} from '@/types'

interface EventState {
  listQuery: EventListQuery
  page: number
  pageSize: number
  items: EventSummary[]
  total: number
  detailCache: Record<string, EventDetail>
}

export const useEventStore = defineStore('event', {
  state: (): EventState => ({
    listQuery: {},
    page: 1,
    pageSize: 20,
    items: [],
    total: 0,
    detailCache: {},
  }),

  actions: {
    /** 查询活动列表；传入完整查询条件（含分页），避免上一页筛选残留。 */
    async fetchList(query: EventListQuery = {}): Promise<Paginated<EventSummary>> {
      this.listQuery = { ...query }
      this.page = query.page ?? 1
      this.pageSize = query.page_size ?? this.pageSize
      const response = await listEvents(this.listQuery)
      this.items = response.data
      this.total = response.meta.total
      return response
    },

    /** 查询活动详情并写入缓存；`force` 用于动作后强制刷新。 */
    async fetchDetail(id: string, force = false): Promise<EventDetail> {
      const cached = this.detailCache[id]
      if (!force && cached) return cached
      const detail = await getEvent(id)
      this.detailCache[id] = detail
      return detail
    },

    /** 活动变更后使详情缓存失效；不传 id 时清空全部。 */
    invalidateDetail(id?: string): void {
      if (id === undefined) {
        this.detailCache = {}
        return
      }
      delete this.detailCache[id]
    },

    /** 列表数据失效，下一次进入列表页重新请求。 */
    invalidateList(): void {
      this.items = []
      this.total = 0
    },
  },
})
