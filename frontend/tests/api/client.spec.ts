import { afterEach, describe, expect, it, vi } from 'vitest'
import { HttpResponse, delay, http as mswHttp } from 'msw'
import { server } from '../msw/server'
import { ApiError, setUnauthorizedHandler } from '@/api/client'
import { getMe, login } from '@/api/auth'
import { createUser, listUsers } from '@/api/users'
import { getAccessToken, setTokens } from '@/utils/tokenStorage'

const authUser = {
  id: 'u1',
  username: 'admin',
  display_name: '管理员',
  role: 'admin' as const,
  status: 'active' as const,
}

const expiredBody = {
  error: {
    code: 'AUTH_TOKEN_EXPIRED',
    message: '令牌已过期',
    request_id: 'req-expired',
  },
}

afterEach(() => {
  setUnauthorizedHandler(null)
})

describe('api/client 令牌与 401 刷新', () => {
  it('为请求注入 Authorization 头', async () => {
    setTokens('access-123', 'refresh-123')
    let observed: string | null = null

    server.use(
      mswHttp.get('*/api/v1/users', ({ request }) => {
        observed = request.headers.get('authorization')
        return HttpResponse.json({
          data: [],
          meta: { page: 1, page_size: 20, total: 0, total_pages: 0 },
        })
      }),
    )

    await listUsers()

    expect(observed).toBe('Bearer access-123')
  })

  it('并发 401 只发起一次刷新，并重放两个原请求', async () => {
    setTokens('old-token', 'refresh-token')
    let refreshCalls = 0
    let meCalls = 0

    server.use(
      mswHttp.post('*/api/v1/auth/refresh', async () => {
        refreshCalls += 1
        await delay(10)
        return HttpResponse.json({
          data: { access_token: 'new-token', token_type: 'bearer', expires_in: 1800 },
        })
      }),
      mswHttp.get('*/api/v1/auth/me', ({ request }) => {
        meCalls += 1
        if (request.headers.get('authorization') === 'Bearer new-token') {
          return HttpResponse.json({ data: authUser })
        }
        return HttpResponse.json(expiredBody, {
          status: 401,
          headers: { 'X-Request-Id': 'req-expired' },
        })
      }),
    )

    const [first, second] = await Promise.all([getMe(), getMe()])

    expect(refreshCalls).toBe(1)
    expect(meCalls).toBe(4) // 2 次原始请求 + 2 次重放
    expect(first).toEqual(authUser)
    expect(second).toEqual(authUser)
    expect(getAccessToken()).toBe('new-token')
  })

  it('登录接口 401 不触发刷新', async () => {
    setTokens('old-token', 'refresh-token')
    let refreshCalls = 0

    server.use(
      mswHttp.post('*/api/v1/auth/refresh', () => {
        refreshCalls += 1
        return HttpResponse.json({ data: { access_token: 'new-token' } })
      }),
      mswHttp.post('*/api/v1/auth/login', () =>
        HttpResponse.json(
          {
            error: {
              code: 'AUTH_INVALID_CREDENTIALS',
              message: '用户名或密码错误',
              request_id: 'req-login',
            },
          },
          { status: 401 },
        ),
      ),
    )

    await expect(login({ username: 'admin', password: 'wrong' })).rejects.toMatchObject({
      status: 401,
      code: 'AUTH_INVALID_CREDENTIALS',
      requestId: 'req-login',
    })
    expect(refreshCalls).toBe(0)
  })

  it('刷新失败时通知会话失效并清空令牌', async () => {
    setTokens('old-token', 'bad-refresh')
    const handler = vi.fn()
    setUnauthorizedHandler(handler)

    server.use(
      mswHttp.get('*/api/v1/auth/me', () =>
        HttpResponse.json(expiredBody, {
          status: 401,
          headers: { 'X-Request-Id': 'req-expired' },
        }),
      ),
      mswHttp.post('*/api/v1/auth/refresh', () =>
        HttpResponse.json(
          {
            error: {
              code: 'AUTH_TOKEN_EXPIRED',
              message: '刷新令牌已过期',
              request_id: 'req-refresh',
            },
          },
          { status: 401 },
        ),
      ),
    )

    await expect(getMe()).rejects.toMatchObject({ status: 401 })
    expect(handler).toHaveBeenCalledTimes(1)
    expect(handler.mock.calls[0]?.[0]).toBeTypeOf('string')
    expect(getAccessToken()).toBeNull()
  })
})

describe('api/client 错误归一', () => {
  it('标准错误包归一为 ApiError，并带 details/requestId', async () => {
    setTokens('access-123', 'refresh-123')
    server.use(
      mswHttp.post('*/api/v1/users', () =>
        HttpResponse.json(
          {
            error: {
              code: 'USERNAME_TAKEN',
              message: '用户名已存在',
              details: { field: 'username' },
              request_id: 'req-409',
            },
          },
          { status: 409, headers: { 'X-Request-Id': 'req-409' } },
        ),
      ),
    )

    const error = await createUser({
      username: 'admin',
      display_name: '管理员',
      password: 'password123',
    }).catch((caught: unknown) => caught)

    expect(error).toBeInstanceOf(ApiError)
    const apiError = error as ApiError
    expect(apiError.status).toBe(409)
    expect(apiError.code).toBe('USERNAME_TAKEN')
    expect(apiError.message).toBe('用户名已存在')
    expect(apiError.details).toEqual({ field: 'username' })
    expect(apiError.requestId).toBe('req-409')
  })

  it('网络错误归一为 NETWORK_ERROR', async () => {
    server.use(mswHttp.get('*/api/v1/users', () => HttpResponse.error()))

    const error = await listUsers().catch((caught: unknown) => caught)

    expect(error).toBeInstanceOf(ApiError)
    const apiError = error as ApiError
    expect(apiError.status).toBe(0)
    expect(apiError.code).toBe('NETWORK_ERROR')
  })

  it('网关错误（无标准包）按 HTTP 状态兜底', async () => {
    server.use(
      mswHttp.get('*/api/v1/users', () =>
        new HttpResponse('<html>Bad Gateway</html>', {
          status: 502,
          headers: { 'Content-Type': 'text/html', 'X-Request-Id': 'req-gateway' },
        }),
      ),
    )

    const error = await listUsers().catch((caught: unknown) => caught)

    expect(error).toBeInstanceOf(ApiError)
    const apiError = error as ApiError
    expect(apiError.status).toBe(502)
    expect(apiError.code).toBe('INTERNAL_ERROR')
    expect(apiError.requestId).toBe('req-gateway')
  })
})
