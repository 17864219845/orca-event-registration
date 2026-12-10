import type { Router } from 'vue-router'
import { resetSession } from '@/stores/session'
import { useAuthStore } from '@/stores/auth'

const APP_NAME = '活动报名系统'

/**
 * 路由守卫（05 §6）：
 * 1. 设置 document.title
 * 2. 公开页放行；已登录访问 /login 跳活动列表
 * 3. 需登录但无令牌 → /login?redirect=<fullPath>
 * 4. 有令牌但用户未加载 → GET /auth/me（失败清会话跳登录）
 * 5. meta.roles 不匹配 → /403
 */
export function setupGuards(router: Router): void {
  router.beforeEach(async (to) => {
    document.title = to.meta.title ? `${to.meta.title} · ${APP_NAME}` : APP_NAME

    const auth = useAuthStore()

    if (to.name === 'login' && auth.hasToken) {
      return { name: 'event-list' }
    }

    if (to.meta.public === true) {
      return true
    }

    if (!auth.hasToken) {
      return { name: 'login', query: { redirect: to.fullPath } }
    }

    if (!auth.user) {
      try {
        await auth.fetchMe()
      } catch {
        resetSession()
        return { name: 'login', query: { redirect: to.fullPath } }
      }
    }

    const roles = to.meta.roles
    if (roles && roles.length > 0 && !auth.hasRole(roles)) {
      return { name: 'forbidden' }
    }

    return true
  })
}
