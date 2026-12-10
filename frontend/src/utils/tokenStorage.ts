/**
 * 令牌持久化（05 §4、03 §3）。
 * 仅存 `localStorage`；不写 URL、不打日志。
 */

const ACCESS_TOKEN_KEY = 'event-registration.access_token'
const REFRESH_TOKEN_KEY = 'event-registration.refresh_token'

function getStorage(): Storage | null {
  try {
    return typeof window !== 'undefined' ? window.localStorage : null
  } catch {
    return null
  }
}

export function getAccessToken(): string | null {
  return getStorage()?.getItem(ACCESS_TOKEN_KEY) ?? null
}

export function getRefreshToken(): string | null {
  return getStorage()?.getItem(REFRESH_TOKEN_KEY) ?? null
}

export function setAccessToken(accessToken: string): void {
  getStorage()?.setItem(ACCESS_TOKEN_KEY, accessToken)
}

export function setTokens(accessToken: string, refreshToken: string): void {
  const storage = getStorage()
  if (!storage) return
  storage.setItem(ACCESS_TOKEN_KEY, accessToken)
  storage.setItem(REFRESH_TOKEN_KEY, refreshToken)
}

export function clearTokens(): void {
  const storage = getStorage()
  if (!storage) return
  storage.removeItem(ACCESS_TOKEN_KEY)
  storage.removeItem(REFRESH_TOKEN_KEY)
}
