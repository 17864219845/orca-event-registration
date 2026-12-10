/**
 * E2E 环境变量加载与常量。
 *
 * Playwright 不会自动读取 `.env`。这里只做最小实现：
 * 1. 先读仓库根 `.env`，再读 `e2e/.env`（后者覆盖前者）；
 * 2. 已存在的进程环境变量优先级最高，绝不被文件覆盖；
 * 3. 不支持变量插值，避免把 shell 语义带进测试。
 */
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

export const E2E_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
export const REPO_ROOT = path.resolve(E2E_ROOT, '..')
export const STATE_DIR = path.join(E2E_ROOT, '.state')
export const ACCOUNTS_FILE = path.join(STATE_DIR, 'accounts.json')

function parseEnvFile(file: string): Record<string, string> {
  const result: Record<string, string> = {}
  if (!fs.existsSync(file)) return result

  const text = fs.readFileSync(file, 'utf8')
  for (const rawLine of text.split(/\r?\n/)) {
    let line = rawLine.trim()
    if (!line || line.startsWith('#')) continue
    if (line.startsWith('export ')) line = line.slice('export '.length).trim()

    const separator = line.indexOf('=')
    if (separator <= 0) continue

    const key = line.slice(0, separator).trim()
    let value = line.slice(separator + 1).trim()
    if (
      (value.startsWith('"') && value.endsWith('"')) ||
      (value.startsWith("'") && value.endsWith("'"))
    ) {
      value = value.slice(1, -1)
    } else {
      const comment = value.indexOf(' #')
      if (comment >= 0) value = value.slice(0, comment).trim()
    }
    result[key] = value
  }
  return result
}

let envLoaded = false

export function loadEnv(): void {
  if (envLoaded) return
  envLoaded = true

  const preexisting = new Set(Object.keys(process.env))
  const merged: Record<string, string> = {
    ...parseEnvFile(path.join(REPO_ROOT, '.env')),
    ...parseEnvFile(path.join(E2E_ROOT, '.env')),
  }

  for (const [key, value] of Object.entries(merged)) {
    if (!preexisting.has(key)) process.env[key] = value
  }
}

loadEnv()

function trimTrailingSlashes(value: string): string {
  return value.replace(/\/+$/, '')
}

function intEnv(name: string, fallback: number): number {
  const raw = process.env[name]
  if (!raw) return fallback
  const parsed = Number.parseInt(raw, 10)
  return Number.isFinite(parsed) ? parsed : fallback
}

export const BASE_URL = trimTrailingSlashes(process.env.BASE_URL?.trim() || 'http://localhost')

const rawApiPrefix = process.env.E2E_API_PREFIX?.trim() || '/api/v1'
export const API_PATH_PREFIX = `/${rawApiPrefix.replace(/^\/+|\/+$/g, '')}`
export const API_BASE_URL = `${BASE_URL}${API_PATH_PREFIX}`

/** compose 内置 webServer 轮询用；默认 /healthz，可通过 E2E_HEALTH_URL 覆盖。 */
export const HEALTH_URL =
  process.env.E2E_HEALTH_URL?.trim() || `${BASE_URL}/healthz`

/** global-setup 用 /readyz 确认数据库可用；开发模式可跳过。 */
export const READY_URL = process.env.E2E_READY_URL?.trim() || `${BASE_URL}/readyz`

export const NO_SERVER = process.env.E2E_NO_SERVER === '1'
export const REUSE_SERVER = process.env.E2E_REUSE_SERVER === '1'
export const SKIP_HEALTHCHECK = process.env.E2E_SKIP_HEALTHCHECK === '1'
export const SKIP_SETUP = process.env.E2E_SKIP_SETUP === '1'

export const ADMIN_USER = process.env.E2E_ADMIN_USER?.trim() || process.env.ADMIN_USERNAME?.trim() || 'admin'
export const ADMIN_PASSWORD =
  process.env.E2E_ADMIN_PASSWORD?.trim() || process.env.ADMIN_INITIAL_PASSWORD?.trim() || ''

export const ACCOUNT_PASSWORD =
  process.env.E2E_ACCOUNT_PASSWORD?.trim() || ADMIN_PASSWORD

export type TestRole = 'organizer' | 'participant' | 'participant2'

export interface AccountSpec {
  role: TestRole
  username: string
  displayName: string
  password: string
}

export const ORGANIZER_USER =
  process.env.E2E_ORGANIZER_USER?.trim() || 'e2e_organizer'
export const PARTICIPANT_USER =
  process.env.E2E_PARTICIPANT_USER?.trim() || 'e2e_participant'
export const PARTICIPANT2_USER =
  process.env.E2E_PARTICIPANT2_USER?.trim() || 'e2e_participant2'

export const ORGANIZER_DISPLAY_NAME =
  process.env.E2E_ORGANIZER_DISPLAY_NAME?.trim() || 'E2E 组织者'
export const PARTICIPANT_DISPLAY_NAME =
  process.env.E2E_PARTICIPANT_DISPLAY_NAME?.trim() || 'E2E 参与者甲'
export const PARTICIPANT2_DISPLAY_NAME =
  process.env.E2E_PARTICIPANT2_DISPLAY_NAME?.trim() || 'E2E 参与者乙'

export function requireAdminPassword(): string {
  if (!ADMIN_PASSWORD) {
    throw new Error(
      '缺少管理员密码：请设置 e2e/.env 的 E2E_ADMIN_PASSWORD，' +
        '或保证仓库根 .env 中 ADMIN_INITIAL_PASSWORD 与当前管理员密码一致。',
    )
  }
  return ADMIN_PASSWORD
}

export function accountSpecs(): AccountSpec[] {
  if (!ACCOUNT_PASSWORD) {
    throw new Error('缺少测试账号密码：请设置 E2E_ACCOUNT_PASSWORD 或 E2E_ADMIN_PASSWORD。')
  }
  return [
    {
      role: 'organizer',
      username: ORGANIZER_USER,
      displayName: ORGANIZER_DISPLAY_NAME,
      password: ACCOUNT_PASSWORD,
    },
    {
      role: 'participant',
      username: PARTICIPANT_USER,
      displayName: PARTICIPANT_DISPLAY_NAME,
      password: ACCOUNT_PASSWORD,
    },
    {
      role: 'participant2',
      username: PARTICIPANT2_USER,
      displayName: PARTICIPANT2_DISPLAY_NAME,
      password: ACCOUNT_PASSWORD,
    },
  ]
}

/** 性能脚本的默认数据规模仅用于提示，不代表本机已执行。 */
export const PERF_DEFAULT_VUS = intEnv('E2E_PERF_DEFAULT_VUS', 30)
