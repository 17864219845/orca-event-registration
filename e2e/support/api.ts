/**
 * 后端 API 客户端（测试数据准备 + 权限断言）。
 *
 * 使用 Playwright 的 APIRequestContext，自动继承 baseURL 与
 * ignoreHTTPSErrors；所有路径统一加 `/api/v1` 前缀。
 */
import type { APIRequestContext, APIResponse } from '@playwright/test'
import { API_PATH_PREFIX } from './env'

export type UserRole = 'admin' | 'organizer' | 'participant'
export type UserStatus = 'active' | 'disabled'
export type EventStatus = 'draft' | 'published' | 'cancelled' | 'finished'
export type RegistrationStatus = 'registered' | 'checked_in' | 'cancelled'

export interface ApiUser {
  id: string
  username: string
  display_name: string
  role: UserRole
  status: UserStatus
}

export interface TokenPair {
  access_token: string
  refresh_token: string
  token_type: string
  expires_in: number
  user: ApiUser
}

export interface Category {
  id: string
  name: string
  description: string | null
  sort_order: number
  is_active: boolean
}

export interface EventSummary {
  id: string
  title: string
  category: { id: string; name: string }
  status: EventStatus
  start_at: string
  end_at: string
  location: string
  capacity: number
  active_count: number
  registration_deadline: string
}

export interface EventDetail extends EventSummary {
  description: string | null
  organizer: { id: string; username: string; display_name: string }
  cancel_reason: string | null
  is_registered: boolean
}

export interface RegistrationRecord {
  id: string
  event_id: string
  user: ApiUser
  status: RegistrationStatus
  registered_at: string
  cancelled_at: string | null
  checked_in_at: string | null
  checked_in_by: ApiUser | null
}

export interface EventStats {
  capacity: number
  active_count: number
  registered_count: number
  checked_in_count: number
  cancelled_count: number
  remaining: number
  attendance_rate: number | null
}

export interface PageMeta {
  page: number
  page_size: number
  total: number
  total_pages: number
}

export interface Paginated<T> {
  data: T[]
  meta: PageMeta
}

export interface AuditLog {
  id: string
  actor: { id: string; username: string; display_name: string } | null
  actor_role: UserRole
  action: string
  resource_type: string
  resource_id: string | null
  summary: string | null
  request_id: string | null
  created_at: string
}

interface DataEnvelope<T> {
  data: T
}

interface ErrorEnvelope {
  error?: {
    code?: string
    message?: string
    request_id?: string
  }
}

export class ApiRequestError extends Error {
  readonly status: number
  readonly code: string
  readonly body: unknown

  constructor(status: number, code: string, message: string, body: unknown) {
    super(`[${status} ${code}] ${message}`)
    this.name = 'ApiRequestError'
    this.status = status
    this.code = code
    this.body = body
  }

  static async from(response: APIResponse): Promise<ApiRequestError> {
    const text = await response.text()
    let body: unknown = text
    try {
      body = JSON.parse(text)
    } catch {
      // 保留原始文本，便于定位代理层 502/504。
    }
    const envelope = body as ErrorEnvelope
    const code = envelope?.error?.code ?? 'UNKNOWN'
    const message = envelope?.error?.message ?? text.slice(0, 300) ?? '请求失败'
    return new ApiRequestError(response.status(), code, message, body)
  }
}

function withPrefix(path: string): string {
  const normalized = path.startsWith('/') ? path : `/${path}`
  return `${API_PATH_PREFIX}${normalized}`
}

export class ApiClient {
  constructor(
    private readonly context: APIRequestContext,
    private readonly accessToken?: string,
  ) {}

  withToken(accessToken: string): ApiClient {
    return new ApiClient(this.context, accessToken)
  }

  private headers(contentType = false): Record<string, string> {
    return {
      Accept: 'application/json',
      ...(contentType ? { 'Content-Type': 'application/json' } : {}),
      ...(this.accessToken ? { Authorization: `Bearer ${this.accessToken}` } : {}),
    }
  }

  async raw(
    method: 'GET' | 'POST' | 'PATCH' | 'DELETE',
    path: string,
    payload?: unknown,
  ): Promise<APIResponse> {
    return this.context.fetch(withPrefix(path), {
      method,
      headers: this.headers(payload !== undefined),
      data: payload === undefined ? undefined : JSON.stringify(payload),
      failOnStatusCode: false,
      timeout: 30_000,
    })
  }

  private async json<T>(
    method: 'GET' | 'POST' | 'PATCH' | 'DELETE',
    path: string,
    payload?: unknown,
  ): Promise<T> {
    const response = await this.raw(method, path, payload)
    if (!response.ok()) throw await ApiRequestError.from(response)
    return (await response.json()) as T
  }

  async login(username: string, password: string): Promise<TokenPair> {
    const body = await this.json<DataEnvelope<TokenPair>>('POST', '/auth/login', {
      username,
      password,
    })
    return body.data
  }

  async me(): Promise<ApiUser> {
    return (await this.json<DataEnvelope<ApiUser>>('GET', '/auth/me')).data
  }

  async findUser(username: string): Promise<ApiUser | null> {
    const query = new URLSearchParams({ q: username, page_size: '50' })
    const body = await this.json<Paginated<ApiUser>>('GET', `/users?${query.toString()}`)
    return body.data.find((user) => user.username === username) ?? null
  }

  async createUser(payload: {
    username: string
    display_name: string
    role: UserRole
    password: string
  }): Promise<ApiUser> {
    return (await this.json<DataEnvelope<ApiUser>>('POST', '/users', payload)).data
  }

  async listCategories(): Promise<Category[]> {
    const query = new URLSearchParams({ page_size: '200', include_inactive: 'false' })
    const body = await this.json<Paginated<Category>>('GET', `/categories?${query.toString()}`)
    return body.data
  }

  async createCategory(name: string, description = 'E2E 自动创建'): Promise<Category> {
    return (
      await this.json<DataEnvelope<Category>>('POST', '/categories', {
        name,
        description,
        sort_order: 0,
        is_active: true,
      })
    ).data
  }

  async createEvent(payload: {
    title: string
    description?: string | null
    category_id: string
    start_at: string
    end_at: string
    location: string
    capacity: number
    registration_deadline: string
  }): Promise<EventDetail> {
    return (await this.json<DataEnvelope<EventDetail>>('POST', '/events', payload)).data
  }

  async getEvent(eventId: string): Promise<EventDetail> {
    return (await this.json<DataEnvelope<EventDetail>>('GET', `/events/${eventId}`)).data
  }

  async publishEvent(eventId: string): Promise<EventDetail> {
    return (
      await this.json<DataEnvelope<EventDetail>>('POST', `/events/${eventId}/publish`)
    ).data
  }

  async cancelEvent(eventId: string, reason: string): Promise<EventDetail> {
    return (
      await this.json<DataEnvelope<EventDetail>>('POST', `/events/${eventId}/cancel`, {
        cancel_reason: reason,
      })
    ).data
  }

  async registerForEvent(eventId: string): Promise<RegistrationRecord> {
    return (
      await this.json<DataEnvelope<RegistrationRecord>>(
        'POST',
        `/events/${eventId}/registrations`,
      )
    ).data
  }

  async cancelRegistration(registrationId: string): Promise<RegistrationRecord> {
    return (
      await this.json<DataEnvelope<RegistrationRecord>>(
        'POST',
        `/registrations/${registrationId}/cancel`,
      )
    ).data
  }

  async checkIn(registrationId: string): Promise<RegistrationRecord> {
    return (
      await this.json<DataEnvelope<RegistrationRecord>>(
        'PATCH',
        `/registrations/${registrationId}/check-in`,
      )
    ).data
  }

  async getStats(eventId: string): Promise<EventStats> {
    return (
      await this.json<DataEnvelope<EventStats>>('GET', `/events/${eventId}/stats`)
    ).data
  }

  async listRegistrations(
    eventId: string,
    params: { status?: string; q?: string; page?: number; page_size?: number } = {},
  ): Promise<Paginated<RegistrationRecord>> {
    const query = new URLSearchParams()
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null && value !== '') {
        query.set(key, String(value))
      }
    }
    const suffix = query.size > 0 ? `?${query.toString()}` : ''
    return this.json<Paginated<RegistrationRecord>>(
      'GET',
      `/events/${eventId}/registrations${suffix}`,
    )
  }

  async listAuditLogs(
    params: Record<string, string | number | undefined> = {},
  ): Promise<Paginated<AuditLog>> {
    const query = new URLSearchParams()
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null && value !== '') {
        query.set(key, String(value))
      }
    }
    const suffix = query.size > 0 ? `?${query.toString()}` : ''
    return this.json<Paginated<AuditLog>>('GET', `/audit-logs${suffix}`)
  }
}
