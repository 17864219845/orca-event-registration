import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import { getMe } from '@/api/auth'
import { ApiError } from '@/api/client'
import { routes } from '@/router'
import { setupGuards } from '@/router/guards'
import { useAuthStore } from '@/stores/auth'
import { getAccessToken, setTokens } from '@/utils/tokenStorage'
import type { AuthUser } from '@/types'

vi.mock('@/api/auth', () => ({
  login: vi.fn(),
  getMe: vi.fn(),
  refresh: vi.fn(),
}))

const participant: AuthUser = {
  id: 'u-participant',
  username: 'li01',
  display_name: '李参与',
  role: 'participant',
  status: 'active',
}

const admin: AuthUser = {
  id: 'u-admin',
  username: 'admin',
  display_name: '管理员',
  role: 'admin',
  status: 'active',
}

function createTestRouter(): Router {
  const router = createRouter({ history: createMemoryHistory(), routes })
  setupGuards(router)
  return router
}

describe('router/guards', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    window.localStorage.clear()
    vi.mocked(getMe).mockReset()
  })

  it('未登录访问受保护页面跳登录并带 redirect', async () => {
    const router = createTestRouter()

    await router.push('/manage/users')

    expect(router.currentRoute.value.name).toBe('login')
    expect(router.currentRoute.value.query.redirect).toBe('/manage/users')
  })

  it('有令牌时通过 /auth/me 恢复用户后放行', async () => {
    setTokens('access-1', 'refresh-1')
    vi.mocked(getMe).mockResolvedValue(admin)
    const router = createTestRouter()

    await router.push('/manage/users')

    expect(router.currentRoute.value.name).toBe('user-manage')
    expect(useAuthStore().user).toEqual(admin)
    expect(document.title).toContain('用户管理')
  })

  it('角色不匹配跳转 /403', async () => {
    setTokens('access-1', 'refresh-1')
    vi.mocked(getMe).mockResolvedValue(participant)
    const router = createTestRouter()

    await router.push('/manage/users')

    expect(router.currentRoute.value.name).toBe('forbidden')
  })

  it('已登录访问 /login 直接跳活动列表', async () => {
    setTokens('access-1', 'refresh-1')
    vi.mocked(getMe).mockResolvedValue(participant)
    const router = createTestRouter()

    await router.push('/login')

    expect(router.currentRoute.value.name).toBe('event-list')
  })

  it('恢复用户失败时清空令牌并跳登录', async () => {
    setTokens('access-1', 'refresh-1')
    vi.mocked(getMe).mockRejectedValue(new ApiError(401, 'AUTH_TOKEN_EXPIRED', '令牌已过期'))
    const router = createTestRouter()

    await router.push('/events')

    expect(router.currentRoute.value.name).toBe('login')
    expect(getAccessToken()).toBeNull()
  })

  it('公开页面无需登录即可访问', async () => {
    const router = createTestRouter()

    await router.push('/not-exists')

    expect(router.currentRoute.value.name).toBe('not-found')
  })
})
