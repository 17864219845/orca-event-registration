/**
 * 错误码 → 用户文案映射（03 §7）。
 * 通用场景优先使用服务端 `message`，这里只覆盖需要前端补充口径的错误。
 */
export const ERROR_MESSAGES: Record<string, string> = {
  AUTH_INVALID_CREDENTIALS: '用户名或密码错误',
  AUTH_ACCOUNT_DISABLED: '账号已停用，请联系管理员',
  AUTH_TOKEN_INVALID: '登录状态已失效，请重新登录',
  AUTH_TOKEN_EXPIRED: '登录状态已失效，请重新登录',
  FORBIDDEN: '没有权限执行该操作',
  NOT_FOUND: '资源不存在或已删除',
  VALIDATION_ERROR: '提交内容不合法，请检查后重试',
  EVENT_STATUS_INVALID: '当前活动状态不允许该操作',
  EVENT_NOT_PUBLISHED: '活动未发布，无法执行该操作',
  EVENT_NOT_FINISHED: '活动尚未到结束时间',
  EVENT_FIELD_LOCKED: '活动发布后该字段已锁定',
  EVENT_TIME_INVALID: '活动时间不合法，请检查开始/结束/截止时间',
  EVENT_CAPACITY_BELOW_REGISTERED: '容量不能小于当前有效报名数',
  EVENT_ORGANIZER_UNCHANGED: '目标组织者与当前组织者相同',
  EVENT_ORGANIZER_INVALID: '目标用户不是可用的组织者',
  REGISTRATION_FULL: '活动名额已满',
  REGISTRATION_CLOSED: '报名已关闭',
  REGISTRATION_DUPLICATED: '你已报名该活动',
  REGISTRATION_STATUS_INVALID: '当前报名状态不允许该操作',
  REGISTRATION_CANCEL_CLOSED: '活动已开始，无法取消报名',
  CATEGORY_IN_USE: '该分类下存在活动，无法删除',
  CATEGORY_INACTIVE: '分类已停用',
  CATEGORY_NAME_TAKEN: '分类名称已存在',
  USERNAME_TAKEN: '用户名已存在',
  EMAIL_TAKEN: '邮箱已存在',
  USER_IN_USE: '该用户仍有未删除活动或有效报名，无法删除',
  USER_LAST_ADMIN: '不能删除或降级最后一个管理员',
  USER_SELF_OPERATION: '不能对自己执行该操作',
  RATE_LIMITED: '操作过于频繁，请稍后重试',
  SERVICE_UNAVAILABLE: '服务暂时不可用，请稍后重试',
  INTERNAL_ERROR: '服务器内部错误，请稍后重试',
  NETWORK_ERROR: '网络异常，请检查网络连接后重试',
}

/** 依次回退：错误码文案 → 服务端 message → 通用兜底。 */
export function resolveErrorMessage(error: {
  code?: string
  message?: string
} | null | undefined): string {
  if (!error) return '操作失败，请稍后重试'
  if (error.code && ERROR_MESSAGES[error.code]) return ERROR_MESSAGES[error.code]
  if (error.message) return error.message
  return '操作失败，请稍后重试'
}
