import type { UserRole, UserStatus } from './enums'

/** `GET /auth/me` 与登录响应中的用户信息（03 §6.1、§6.13 #3）。 */
export interface AuthUser {
  id: string
  username: string
  display_name: string
  role: UserRole
  status: UserStatus
}

export interface LoginRequest {
  username: string
  password: string
}

export interface LoginResponse {
  access_token: string
  refresh_token: string
  token_type: string
  expires_in: number
  user: AuthUser
}

export interface RefreshRequest {
  refresh_token: string
}

export interface RefreshResponse {
  access_token: string
  token_type: string
  expires_in: number
}
