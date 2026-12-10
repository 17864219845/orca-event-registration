import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { getMe, login } from '@/api/auth'
import { ApiError } from '@/api/client'
import { useAuthStore } from '@/stores/auth'
import { getAccessToken, getRefreshToken, setTokens } from '@/utils/tokenStorage'
import type { AuthUser } from '@/types'

vi.mock('@/api/auth', () => ({
  login: vi.fn(),
  getMe: vi.fn(),
  refresh: vi.fn(),
}))

const adminUser: AuthUser = {
  id: 'u-admin',
  username: 'admin',
  display_name: '管理员',
  role: 'admin',
  status: 'active',
}

describe('stores/auth', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    window.localStorage.clear()
  })

  it('登录成功写入令牌与用户，并可判断角色', async () => {
    vi.mocked(login).mockResolvedValue({
      access_token: 'access-1',
      refresh_token: 'refresh-1',
      token_type: 'bearer',
      expires_in: 1800,
      user: adminUser,
    })

    const store = useAuthStore()
    const user = await store.login('admin', 'password123')

    expect(user).toEqual(adminUser)
    expect(store.status).toBe('authenticated')
    expect(store.user).toEqual(adminUser)
    expect(store.isAuthenticated).toBe(true)
    expect(store.hasRole('admin')).toBe(true)
    expect(store.hasRole(['organizer', 'participant'])).toBe(false)
    expect(getAccessToken()).toBe('access-1')
    expect(getRefreshToken()).toBe('refresh-1')
  })

  it('登录失败进入 anonymous 状态且不写入令牌', async () => {
    vi.mocked(login).mockRejectedValue(
      new ApiError(401, 'AUTH_INVALID_CREDENTIALS', '用户名或密码错误'),
    )

    const store = useAuthStore()
    await expect(store.login('admin', 'wrong')).rejects.toThrow('用户名或密码错误')

    expect(store.status).toBe('anonymous')
    expect(store.user).toBeNull()
    expect(getAccessToken()).toBeNull()
  })

  it('刷新页面后用 /auth/me 恢复用户', async () => {
    setTokens('access-restore', 'refresh-restore')
    vi.mocked(getMe).mockResolvedValue(adminUser)

    const store = useAuthStore()
    expect(store.hasToken).toBe(true)
    expect(store.user).toBeNull()

    await store.fetchMe()

    expect(store.user).toEqual(adminUser)
    expect(store.status).toBe('authenticated')
  })

  it('登出清空令牌与用户', async () => {
    setTokens('access-1', 'refresh-1')
    vi.mocked(getMe).mockResolvedValue(adminUser)
    const store = useAuthStore()
    await store.fetchMe()

    store.logout()

    expect(store.user).toBeNull()
    expect(store.accessToken).toBeNull()
    expect(store.hasToken).toBe(false)
    expect(getAccessToken()).toBeNull()
    expect(getRefreshToken()).toBeNull()
  })
})
