import type {
  AuditAction,
  EventStatus,
  RegistrationClosedReason,
  RegistrationStatus,
  ResourceType,
  UserRole,
  UserStatus,
} from '@/types'

/** Element Plus `el-tag` 支持的语义色（默认主题）。 */
export type TagType = 'success' | 'info' | 'warning' | 'danger'

export const ROLE_LABELS: Record<UserRole, string> = {
  admin: '管理员',
  organizer: '组织者',
  participant: '参与者',
}

export const ROLE_OPTIONS = (Object.keys(ROLE_LABELS) as UserRole[]).map((value) => ({
  value,
  label: ROLE_LABELS[value],
}))

export const USER_STATUS_LABELS: Record<UserStatus, string> = {
  active: '启用',
  disabled: '停用',
}

export const USER_STATUS_OPTIONS = (Object.keys(USER_STATUS_LABELS) as UserStatus[]).map(
  (value) => ({ value, label: USER_STATUS_LABELS[value] }),
)

export const USER_STATUS_TAG_TYPES: Record<UserStatus, TagType> = {
  active: 'success',
  disabled: 'info',
}

export const EVENT_STATUS_LABELS: Record<EventStatus, string> = {
  draft: '草稿',
  published: '已发布',
  cancelled: '已取消',
  finished: '已结束',
}

export const EVENT_STATUS_OPTIONS = (Object.keys(EVENT_STATUS_LABELS) as EventStatus[]).map(
  (value) => ({ value, label: EVENT_STATUS_LABELS[value] }),
)

export const EVENT_STATUS_TAG_TYPES: Record<EventStatus, TagType> = {
  draft: 'info',
  published: 'success',
  cancelled: 'danger',
  finished: 'warning',
}

export const REGISTRATION_STATUS_LABELS: Record<RegistrationStatus, string> = {
  registered: '已报名',
  checked_in: '已签到',
  cancelled: '已取消',
}

export const REGISTRATION_STATUS_OPTIONS = (
  Object.keys(REGISTRATION_STATUS_LABELS) as RegistrationStatus[]
).map((value) => ({ value, label: REGISTRATION_STATUS_LABELS[value] }))

export const REGISTRATION_STATUS_TAG_TYPES: Record<RegistrationStatus, TagType> = {
  registered: 'warning',
  checked_in: 'success',
  cancelled: 'info',
}

/** 名单/导出筛选项（02 §3.4），含 `active`/`all` 别名。 */
export const REGISTRATION_FILTER_OPTIONS = [
  { value: 'active', label: '有效报名' },
  { value: 'registered', label: '已报名' },
  { value: 'checked_in', label: '已签到' },
  { value: 'cancelled', label: '已取消' },
  { value: 'all', label: '全部' },
] as const

export const REGISTRATION_CLOSED_REASON_LABELS: Record<RegistrationClosedReason, string> = {
  not_published: '活动尚未发布',
  started: '活动已开始',
  deadline_passed: '报名已截止',
  full: '名额已满',
}

export const AUDIT_ACTION_LABELS: Record<AuditAction, string> = {
  'auth.login': '登录',
  'user.create': '创建用户',
  'user.update': '编辑用户',
  'user.delete': '删除用户',
  'category.create': '创建分类',
  'category.update': '编辑分类',
  'category.delete': '删除分类',
  'event.create': '创建活动',
  'event.update': '编辑活动',
  'event.publish': '发布活动',
  'event.cancel': '取消活动',
  'event.finish': '结束活动',
  'event.transfer': '转移组织者',
  'event.delete': '删除活动',
  'registration.create': '报名',
  'registration.cancel': '取消报名',
  'registration.check_in': '签到',
  'registration.export': '导出名单',
}

export const AUDIT_ACTION_OPTIONS = (Object.keys(AUDIT_ACTION_LABELS) as AuditAction[]).map(
  (value) => ({ value, label: AUDIT_ACTION_LABELS[value] }),
)

export const RESOURCE_TYPE_LABELS: Record<ResourceType, string> = {
  user: '用户',
  category: '分类',
  event: '活动',
  registration: '报名',
  auth: '认证',
}

export const RESOURCE_TYPE_OPTIONS = (Object.keys(RESOURCE_TYPE_LABELS) as ResourceType[]).map(
  (value) => ({ value, label: RESOURCE_TYPE_LABELS[value] }),
)
