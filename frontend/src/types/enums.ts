/**
 * 枚举取值唯一来源：docs/02-数据模型.md §3。
 * 前端不自定义枚举；新增取值前先修改 02/03 契约。
 */

export type UserRole = 'admin' | 'organizer' | 'participant'

export type UserStatus = 'active' | 'disabled'

export type EventStatus = 'draft' | 'published' | 'cancelled' | 'finished'

export type RegistrationStatus = 'registered' | 'checked_in' | 'cancelled'

/** 名单/导出筛选别名（02 §3.4）；别名只用于查询参数，不是报名记录状态。 */
export type RegistrationStatusFilter = RegistrationStatus | 'active' | 'all'

/** 活动详情派生字段（02 §3.7）。 */
export type RegistrationClosedReason =
  | 'not_published'
  | 'started'
  | 'deadline_passed'
  | 'full'

export type AuditAction =
  | 'auth.login'
  | 'user.create'
  | 'user.update'
  | 'user.delete'
  | 'category.create'
  | 'category.update'
  | 'category.delete'
  | 'event.create'
  | 'event.update'
  | 'event.publish'
  | 'event.cancel'
  | 'event.finish'
  | 'event.transfer'
  | 'event.delete'
  | 'registration.create'
  | 'registration.cancel'
  | 'registration.check_in'
  | 'registration.export'

export type ResourceType = 'user' | 'category' | 'event' | 'registration' | 'auth'

export type SortDirection = 'asc' | 'desc'

/** 支持 `sort=field` 与 `sort=-field` 两种写法（03 §1）。 */
export type SortParam<Field extends string> = Field | `-${Field}`

export type EventSortField = 'start_at' | 'created_at' | 'title'
export type UserSortField = 'username' | 'created_at' | 'last_login_at'
export type CategorySortField = 'sort_order' | 'created_at' | 'name'
export type RegistrationSortField = 'registered_at' | 'checked_in_at'
export type MyRegistrationSortField = 'registered_at'
export type AuditLogSortField = 'created_at'
