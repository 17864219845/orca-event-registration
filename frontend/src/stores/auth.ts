import { defineStore } from 'pinia'
import { getMe, login as loginApi } from '@/api/auth'
import type { AuthUser, UserRole } from '@/types'
import { clearTokens, getAccessToken, getRefreshToken, setTokens } from '@/utils/tokenStorage'

export type AuthStatus = 'idle' | 'loading' | 'authenticated' | 'anonymous'

interface AuthState {
  accessToken: string | null
  refreshToken: string | null
  user: AuthUser | null
  status: AuthStatus
}

export const useAuthStore = defineStore('auth', {
  state: (): AuthState => ({
    accessToken: getAccessToken(),
    refreshToken: getRefreshToken(),
    user: null,
    status: 'idle',
  }),

  getters: {
    /** 是否有可用令牌（刷新页面后 user 尚未恢复时仍为 true）。 */
    hasToken(state): boolean {
      return Boolean(state.accessToken)
    },
    isAuthenticated(state): boolean {
      return Boolean(state.accessToken && state.user)
    },
    role(state): UserRole | null {
      return state.user?.role ?? null
    },
    /** 角色判断统一入口；接受单个角色或角色数组。 */
    hasRole(state) {
      return (roles: UserRole | readonly UserRole[]): boolean => {
        if (!state.user) return false
        const list: readonly UserRole[] = typeof roles === 'string' ? [roles] : roles
        return list.includes(state.user.role)
      }
    },
  },

  actions: {
    async login(username: string, password: string): Promise<AuthUser> {
      this.status = 'loading'
      try {
        const result = await loginApi({ username, password })
        setTokens(result.access_token, result.refresh_token)
        this.accessToken = result.access_token
        this.refreshToken = result.refresh_token
        this.user = result.user
        this.status = 'authenticated'
        return result.user
      } catch (error) {
        this.status = 'anonymous'
        this.user = null
        throw error
      }
    },

    /** 刷新页面后通过 `/auth/me` 恢复用户信息（05 §6）。 */
    async fetchMe(): Promise<AuthUser | null> {
      if (!this.accessToken) return null
      this.status = 'loading'
      try {
        const user = await getMe()
        this.user = user
        this.status = 'authenticated'
        return user
      } catch (error) {
        this.user = null
        this.status = 'anonymous'
        throw error
      }
    },

    async ensureUser(): Promise<AuthUser | null> {
      if (this.user) return this.user
      return this.fetchMe()
    },

    /** 仅清理本 store 与本地令牌；完整会话重置见 stores/session.ts。 */
    clearSession(): void {
      clearTokens()
      this.accessToken = null
      this.refreshToken = null
      this.user = null
      this.status = 'idle'
    },

    logout(): void {
      this.clearSession()
    },
  },
})
