import type {
  EventSortField,
  EventStatus,
  RegistrationClosedReason,
  SortParam,
} from './enums'
import type { PageQuery } from './common'
import type { MyRegistrationSummary } from './registration'

export interface CategoryRef {
  id: string
  name: string
}

/** 活动组织者专用对象，不含 username（03 §6.12 EventDetail）。 */
export interface OrganizerRef {
  id: string
  display_name: string
}

/** 活动列表项（03 §6.12 EventSummary）。 */
export interface EventSummary {
  id: string
  title: string
  category: CategoryRef
  status: EventStatus
  start_at: string
  end_at: string
  location: string
  capacity: number
  active_count: number
  registration_deadline: string
}

/** 活动详情 / 创建 / 编辑 / 状态动作响应（03 §6.12 EventDetail）。 */
export interface EventDetail {
  id: string
  title: string
  description: string | null
  category: CategoryRef
  organizer: OrganizerRef
  status: EventStatus
  start_at: string
  end_at: string
  location: string
  capacity: number
  active_count: number
  registration_deadline: string
  /** 服务端同一次计算，前端不自行推导（03 §6.3）。 */
  registration_open: boolean
  registration_closed_reason: RegistrationClosedReason | null
  is_registered: boolean
  my_registration: MyRegistrationSummary | null
  published_at: string | null
  cancelled_at: string | null
  finished_at: string | null
  cancel_reason: string | null
  created_at: string
  updated_at: string
}

export interface EventStats {
  capacity: number
  active_count: number
  registered_count: number
  checked_in_count: number
  cancelled_count: number
  remaining: number
  /** 3 位小数；活动已取消时为 null（05 §3.7 展示为「—」）。 */
  attendance_rate: number | null
}

export interface EventListQuery extends PageQuery {
  q?: string
  category_id?: string
  status?: EventStatus
  start_from?: string
  start_to?: string
  mine?: boolean
  sort?: SortParam<EventSortField>
}

export interface CreateEventRequest {
  title: string
  description?: string | null
  category_id: string
  start_at: string
  end_at: string
  location: string
  capacity: number
  registration_deadline: string
}

export interface UpdateEventRequest {
  title?: string
  description?: string | null
  category_id?: string
  start_at?: string
  end_at?: string
  location?: string
  capacity?: number
  registration_deadline?: string
}

export interface CancelEventRequest {
  cancel_reason: string
}

export interface TransferOrganizerRequest {
  organizer_id: string
}
