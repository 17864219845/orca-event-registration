import type {
  EventStatus,
  RegistrationSortField,
  RegistrationStatus,
  RegistrationStatusFilter,
  SortParam,
} from './enums'
import type { PageQuery, UserSummary } from './common'

/** 名单行 / 报名 / 取消 / 签到响应（03 §6.12 RegistrationSummary）。 */
export interface RegistrationSummary {
  id: string
  event_id: string
  user: UserSummary
  status: RegistrationStatus
  registered_at: string
  cancelled_at: string | null
  checked_in_at: string | null
  checked_in_by: UserSummary | null
}

/** 活动详情中的本人报名摘要（03 §6.3）。 */
export interface MyRegistrationSummary {
  id: string
  status: RegistrationStatus
  registered_at: string
  cancelled_at: string | null
  checked_in_at: string | null
  checked_in_by: UserSummary | null
}

/** 我的报名列表中的活动摘要（03 §6.12 MyRegistration）。 */
export interface MyRegistrationEvent {
  id: string
  title: string
  status: EventStatus
  start_at: string
  end_at: string
  location: string
  cancel_reason: string | null
}

/** 我的报名列表项（03 §5.5 #27）。 */
export interface MyRegistration {
  id: string
  event: MyRegistrationEvent
  status: RegistrationStatus
  registered_at: string
  cancelled_at: string | null
  checked_in_at: string | null
  checked_in_by: UserSummary | null
}

export interface RegistrationListQuery extends PageQuery {
  status?: RegistrationStatusFilter
  q?: string
  sort?: SortParam<RegistrationSortField>
}

export interface MyRegistrationListQuery extends PageQuery {
  status?: RegistrationStatus
  event_status?: EventStatus
  sort?: SortParam<'registered_at'>
}
