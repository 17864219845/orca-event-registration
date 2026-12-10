/**
 * Playwright 全局准备：
 * 1. 等待 /readyz（可跳过）；
 * 2. 用 E2E_ADMIN_USER/PASSWORD 登录管理员；
 * 3. 幂等创建组织者与两名参与者；
 * 4. 把 token 与账号信息写入 e2e/.state/accounts.json。
 *
 * 所有测试共享这份快照，避免重复登录触发“5 次/分钟/用户名+IP”的登录限流。
 */
import fs from 'node:fs'
import { request } from '@playwright/test'
import {
  ADMIN_PASSWORD,
  ADMIN_USER,
  BASE_URL,
  READY_URL,
  SKIP_HEALTHCHECK,
  SKIP_SETUP,
  STATE_DIR,
  ACCOUNTS_FILE,
  requireAdminPassword,
  accountSpecs,
  type AccountSpec,
} from './support/env'
import { ApiClient, ApiRequestError } from './support/api'
import type { AccountsFile, StoredAccount } from './support/accounts'

async function ensureAccount(
  anonymousApi: ApiClient,
  adminApi: ApiClient,
  spec: AccountSpec,
): Promise<StoredAccount> {
  const expectedRole = spec.role === 'organizer' ? 'organizer' : 'participant'
  let user = await adminApi.findUser(spec.username)

  if (!user) {
    try {
      user = await adminApi.createUser({
        username: spec.username,
        display_name: spec.displayName,
        role: expectedRole,
        password: spec.password,
      })
    } catch (error) {
      if (error instanceof ApiRequestError && error.code === 'USERNAME_TAKEN') {
        user = await adminApi.findUser(spec.username)
      } else {
        throw error
      }
    }
  }

  if (!user) {
    throw new Error(`无法创建或找到测试账号 ${spec.username}`)
  }

  if (user.role !== expectedRole) {
    throw new Error(
      `测试账号 ${spec.username} 已存在但角色为 ${user.role}，期望 ${expectedRole}；` +
        '请换一个 E2E_*_USER 用户名，避免修改既有账号。',
    )
  }

  let pair
  try {
    pair = await anonymousApi.login(spec.username, spec.password)
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error)
    throw new Error(
      `测试账号 ${spec.username} 已存在但登录失败：${detail}\n` +
        '请把 E2E_ACCOUNT_PASSWORD 改为该账号当前密码，或换一组 E2E_*_USER 用户名。',
    )
  }

  return {
    role: user.role,
    username: user.username,
    displayName: user.display_name,
    password: spec.password,
    id: user.id,
    accessToken: pair.access_token,
    refreshToken: pair.refresh_token,
  }
}

export default async function globalSetup(): Promise<void> {
  if (SKIP_SETUP) {
    console.log('[e2e] E2E_SKIP_SETUP=1，跳过账号初始化，复用 .state/accounts.json')
    return
  }

  const context = await request.newContext({
    baseURL: BASE_URL,
    ignoreHTTPSErrors: true,
    timeout: 30_000,
  })

  try {
    if (!SKIP_HEALTHCHECK) {
      let response
      try {
        response = await context.get(READY_URL)
      } catch (error) {
        throw new Error(
          `无法访问 ${READY_URL}：${String(error)}\n` +
            '请先启动 docker compose（或不设置 E2E_NO_SERVER 让 Playwright 启动），' +
            '并确认 BASE_URL 的协议/端口与实际入口一致。',
        )
      }
      if (!response.ok()) {
        throw new Error(
          `${READY_URL} 返回 ${response.status()}：${(await response.text()).slice(0, 500)}\n` +
            '常见原因：数据库未启动、未执行 migrate/seed，或 BASE_URL 指向了错误的端口。',
        )
      }
    }

    requireAdminPassword()
    const anonymousApi = new ApiClient(context)

    let adminPair
    try {
      adminPair = await anonymousApi.login(ADMIN_USER, ADMIN_PASSWORD)
    } catch (error) {
      const detail = error instanceof Error ? error.message : String(error)
      throw new Error(
        `管理员 ${ADMIN_USER} 登录失败：${detail}\n` +
          '请确认 E2E_ADMIN_PASSWORD（或根 .env 的 ADMIN_INITIAL_PASSWORD）与当前密码一致。',
      )
    }

    if (adminPair.user.role !== 'admin') {
      throw new Error(`账号 ${ADMIN_USER} 的角色是 ${adminPair.user.role}，不是 admin。`)
    }

    const adminApi = anonymousApi.withToken(adminPair.access_token)
    const accounts: Array<[string, StoredAccount]> = []
    for (const spec of accountSpecs()) {
      accounts.push([spec.role, await ensureAccount(anonymousApi, adminApi, spec)])
    }

    const admin: StoredAccount = {
      role: 'admin',
      username: adminPair.user.username,
      displayName: adminPair.user.display_name,
      password: ADMIN_PASSWORD,
      id: adminPair.user.id,
      accessToken: adminPair.access_token,
      refreshToken: adminPair.refresh_token,
    }

    const byRole = Object.fromEntries(accounts) as Record<
      'organizer' | 'participant' | 'participant2',
      StoredAccount
    >

    const payload: AccountsFile = {
      generatedAt: new Date().toISOString(),
      baseURL: BASE_URL,
      admin,
      organizer: byRole.organizer,
      participant: byRole.participant,
      participant2: byRole.participant2,
    }

    fs.mkdirSync(STATE_DIR, { recursive: true })
    const temporary = `${ACCOUNTS_FILE}.tmp`
    fs.writeFileSync(temporary, JSON.stringify(payload, null, 2), { mode: 0o600 })
    fs.renameSync(temporary, ACCOUNTS_FILE)

    console.log(
      `[e2e] 账号就绪：admin=${admin.username}, organizer=${byRole.organizer.username}, ` +
        `participant=${byRole.participant.username}/${byRole.participant2.username}`,
    )
  } finally {
    await context.dispose()
  }
}
