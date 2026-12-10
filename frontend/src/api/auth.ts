import { http } from './client'
import type {
  ApiEnvelope,
  AuthUser,
  LoginRequest,
  LoginResponse,
  RefreshRequest,
  RefreshResponse,
} from '@/types'

/** #1 登录（03 §5.1）。 */
export async function login(payload: LoginRequest): Promise<LoginResponse> {
  const response = await http.post<ApiEnvelope<LoginResponse>>('/auth/login', payload, {
    skipAuth: true,
    skipRefresh: true,
  })
  return response.data
}

/** #2 刷新 access token；常规路径由 client 的 401 刷新自动调用。 */
export async function refresh(payload: RefreshRequest): Promise<RefreshResponse> {
  const response = await http.post<ApiEnvelope<RefreshResponse>>('/auth/refresh', payload, {
    skipAuth: true,
    skipRefresh: true,
  })
  return response.data
}

/** #3 当前登录用户信息（刷新页面恢复登录态）。 */
export async function getMe(): Promise<AuthUser> {
  const response = await http.get<ApiEnvelope<AuthUser>>('/auth/me')
  return response.data
}
