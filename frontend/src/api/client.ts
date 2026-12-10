import axios, {
  type AxiosError,
  type AxiosRequestConfig,
  type AxiosResponse,
  type InternalAxiosRequestConfig,
} from 'axios'
import type { ApiErrorBody } from '@/types'
import { clearTokens, getAccessToken, getRefreshToken, setAccessToken } from '@/utils/tokenStorage'

declare module 'axios' {
  export interface AxiosRequestConfig {
    /** 显式跳过令牌注入（登录/刷新）。 */
    skipAuth?: boolean
    /** 显式跳过 401 刷新（登录/刷新端点）。 */
    skipRefresh?: boolean
    /** 返回完整 AxiosResponse（导出需要读取响应头）。 */
    rawResponse?: boolean
  }

  export interface InternalAxiosRequestConfig {
    skipAuth?: boolean
    skipRefresh?: boolean
    rawResponse?: boolean
    _retry?: boolean
  }
}

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api/v1'

/** 默认 15 秒；导出 75 秒（大于 Nginx 60 秒，确保代理错误优先返回）。 */
export const REQUEST_TIMEOUT = 15_000
export const EXPORT_TIMEOUT = 75_000

/** 前端归一后的错误（05 §5.2）。 */
export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: unknown
  readonly requestId: string | null
  readonly retryAfter: number | null

  constructor(
    status: number,
    code: string,
    message: string,
    details: unknown = null,
    requestId: string | null = null,
    retryAfter: number | null = null,
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
    this.requestId = requestId
    this.retryAfter = retryAfter
    Object.setPrototypeOf(this, ApiError.prototype)
  }
}

export function isApiError(value: unknown): value is ApiError {
  return value instanceof ApiError
}

/** 非 Axios 异常（组件内同步抛错等）也归一为 ApiError。 */
export function toApiError(error: unknown): ApiError {
  if (isApiError(error)) return error
  if (error instanceof Error) {
    return new ApiError(0, 'UNKNOWN_ERROR', error.message)
  }
  return new ApiError(0, 'UNKNOWN_ERROR', '操作失败，请稍后重试')
}

export type UnauthorizedHandler = (redirectPath: string) => void

let unauthorizedHandler: UnauthorizedHandler | null = null

/** 由 main.ts 注入「清会话 + 跳登录」逻辑，避免 api 层直接依赖 router/store。 */
export function setUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  unauthorizedHandler = handler
}

function readHeader(headers: unknown, name: string): string | null {
  if (!headers) return null
  const candidate = headers as {
    get?: (key: string) => unknown
    [key: string]: unknown
  }
  if (typeof candidate.get === 'function') {
    const value = candidate.get(name)
    if (value !== undefined && value !== null) return String(value)
  }
  const direct = candidate[name] ?? candidate[name.toLowerCase()]
  return direct === undefined || direct === null ? null : String(direct)
}

async function readErrorBody(data: unknown): Promise<ApiErrorBody | null> {
  if (!data) return null
  if (typeof Blob !== 'undefined' && data instanceof Blob) {
    try {
      return JSON.parse(await data.text()) as ApiErrorBody
    } catch {
      return null
    }
  }
  if (typeof data === 'string') {
    try {
      return JSON.parse(data) as ApiErrorBody
    } catch {
      return null
    }
  }
  if (typeof data === 'object') return data as ApiErrorBody
  return null
}

function fallbackCode(status: number): string {
  if (status === 0) return 'NETWORK_ERROR'
  if (status === 400) return 'BAD_REQUEST'
  if (status === 401) return 'AUTH_TOKEN_INVALID'
  if (status === 403) return 'FORBIDDEN'
  if (status === 404) return 'NOT_FOUND'
  if (status === 405) return 'METHOD_NOT_ALLOWED'
  if (status === 413) return 'PAYLOAD_TOO_LARGE'
  if (status === 422) return 'VALIDATION_ERROR'
  if (status === 429) return 'RATE_LIMITED'
  if (status === 503) return 'SERVICE_UNAVAILABLE'
  return status >= 500 ? 'INTERNAL_ERROR' : 'HTTP_ERROR'
}

function fallbackMessage(status: number): string {
  if (status === 401) return '登录状态已失效，请重新登录'
  if (status === 403) return '没有权限执行该操作'
  if (status === 404) return '资源不存在或已删除'
  if (status === 405) return '请求方法不被允许'
  if (status === 413) return '请求内容过大'
  if (status === 429) return '操作过于频繁，请稍后重试'
  if (status >= 500) return '服务暂时不可用，请稍后重试'
  return '请求失败，请稍后重试'
}

/** 将 Axios 错误归一为 ApiError：标准错误包优先，网关/网络错误按状态兜底。 */
export async function normalizeAxiosError(error: AxiosError): Promise<ApiError> {
  if (axios.isAxiosError(error) && !error.response) {
    const message =
      error.code === 'ECONNABORTED'
        ? '请求超时，请稍后重试'
        : '网络异常，请检查网络连接后重试'
    return new ApiError(0, 'NETWORK_ERROR', message)
  }

  const response = error.response
  const status = response?.status ?? 0
  const headerRequestId = readHeader(response?.headers, 'x-request-id')
  const body = await readErrorBody(response?.data)

  if (body?.error?.code) {
    return new ApiError(
      status,
      body.error.code,
      body.error.message || fallbackMessage(status),
      body.error.details ?? null,
      body.error.request_id ?? headerRequestId,
      parseRetryAfter(response?.headers),
    )
  }

  return new ApiError(
    status,
    fallbackCode(status),
    fallbackMessage(status),
    null,
    headerRequestId,
    parseRetryAfter(response?.headers),
  )
}

function parseRetryAfter(headers: unknown): number | null {
  const raw = readHeader(headers, 'retry-after')
  if (!raw) return null
  const seconds = Number.parseInt(raw, 10)
  return Number.isFinite(seconds) ? seconds : null
}

export const service = axios.create({
  baseURL: API_BASE_URL,
  timeout: REQUEST_TIMEOUT,
  headers: { Accept: 'application/json' },
})

service.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  if (!config.skipAuth) {
    const token = getAccessToken()
    if (token) config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

let refreshPromise: Promise<string> | null = null
let unauthorizedNotified = false

function isAuthEndpoint(url: string | undefined): boolean {
  if (!url) return false
  return url.includes('/auth/login') || url.includes('/auth/refresh')
}

async function requestRefreshToken(): Promise<string> {
  const refreshToken = getRefreshToken()
  if (!refreshToken) {
    throw new ApiError(401, 'AUTH_TOKEN_INVALID', '登录状态已失效，请重新登录')
  }

  const response = await axios.post<{ data: { access_token: string } }>(
    `${API_BASE_URL}/auth/refresh`,
    { refresh_token: refreshToken },
    { timeout: REQUEST_TIMEOUT },
  )
  const accessToken = response.data?.data?.access_token
  if (!accessToken) {
    throw new ApiError(0, 'INVALID_REFRESH_RESPONSE', '刷新登录状态失败，请重新登录')
  }
  // 本期 refresh token 不轮换（03 §3）。
  setAccessToken(accessToken)
  return accessToken
}

/** 单航班刷新：并发 401 共享同一个刷新请求。 */
function getRefreshPromise(): Promise<string> {
  if (!refreshPromise) {
    unauthorizedNotified = false
    refreshPromise = requestRefreshToken().finally(() => {
      refreshPromise = null
    })
  }
  return refreshPromise
}

function notifyUnauthorized(): void {
  if (unauthorizedNotified) return
  unauthorizedNotified = true
  clearTokens()
  const path =
    typeof window !== 'undefined'
      ? `${window.location.pathname}${window.location.search}`
      : '/'
  unauthorizedHandler?.(path)
}

service.interceptors.response.use(
  (response: AxiosResponse) => {
    return (response.config.rawResponse ? response : response.data) as unknown as AxiosResponse
  },
  async (error: AxiosError) => {
    const config = error.config
    const status = error.response?.status
    const hadAuthHeader = Boolean(config?.headers?.Authorization)

    if (
      status === 401 &&
      config &&
      hadAuthHeader &&
      !config._retry &&
      !config.skipRefresh &&
      !isAuthEndpoint(config.url)
    ) {
      config._retry = true
      try {
        const accessToken = await getRefreshPromise()
        config.headers.Authorization = `Bearer ${accessToken}`
        return service.request(config)
      } catch {
        notifyUnauthorized()
        throw await normalizeAxiosError(error)
      }
    }

    throw await normalizeAxiosError(error)
  },
)

/** 类型化请求助手：成功响应已在拦截器中解包为 `response.data`。 */
export const http = {
  get<T>(url: string, config?: AxiosRequestConfig): Promise<T> {
    return service.get(url, config) as unknown as Promise<T>
  },
  post<T>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T> {
    return service.post(url, data, config) as unknown as Promise<T>
  },
  patch<T>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T> {
    return service.patch(url, data, config) as unknown as Promise<T>
  },
  put<T>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T> {
    return service.put(url, data, config) as unknown as Promise<T>
  },
  delete<T>(url: string, config?: AxiosRequestConfig): Promise<T> {
    return service.delete(url, config) as unknown as Promise<T>
  },
  /** 原始响应（读取 Content-Disposition 等头）。 */
  raw<T>(url: string, config?: AxiosRequestConfig): Promise<AxiosResponse<T>> {
    return service.get(url, { ...config, rawResponse: true }) as unknown as Promise<
      AxiosResponse<T>
    >
  },
}
