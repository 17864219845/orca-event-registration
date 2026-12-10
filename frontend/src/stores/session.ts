import { useAuthStore } from './auth'
import { useCategoryStore } from './category'
import { useEventStore } from './event'
import { useRegistrationStore } from './registration'
import { clearTokens } from '@/utils/tokenStorage'

/**
 * 全局会话清理（05 §4）：显式登出、刷新最终失败、账号切换时调用。
 * 清空本地令牌与 auth 用户信息，并重置各领域 store，避免上一账号数据残留。
 */
export function resetSession(): void {
  clearTokens()
  useAuthStore().$reset()
  useCategoryStore().$reset()
  useEventStore().$reset()
  useRegistrationStore().$reset()
}
