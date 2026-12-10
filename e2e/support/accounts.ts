/**
 * global-setup 生成的测试账号快照。
 *
 * 文件位于 e2e/.state/（已 gitignore），包含短期 access/refresh token
 * 与测试账号密码，仅用于本机/测试环境，禁止提交或用于生产。
 */
import fs from 'node:fs'
import { ACCOUNTS_FILE, BASE_URL, type TestRole } from './env'
import type { UserRole } from './api'

export interface StoredAccount {
  role: UserRole
  username: string
  displayName: string
  password: string
  id: string
  accessToken: string
  refreshToken: string
}

export interface AccountsFile {
  generatedAt: string
  baseURL: string
  admin: StoredAccount
  organizer: StoredAccount
  participant: StoredAccount
  participant2: StoredAccount
}

export function loadAccounts(): AccountsFile {
  if (!fs.existsSync(ACCOUNTS_FILE)) {
    throw new Error(
      `未找到 ${ACCOUNTS_FILE}。请取消 E2E_SKIP_SETUP 后直接执行 npx playwright test，` +
        'global-setup 会创建账号；不要手工伪造该文件。',
    )
  }

  const accounts = JSON.parse(fs.readFileSync(ACCOUNTS_FILE, 'utf8')) as AccountsFile
  if (accounts.baseURL !== BASE_URL) {
    throw new Error(
      `账号快照的 BASE_URL=${accounts.baseURL} 与当前 BASE_URL=${BASE_URL} 不一致；` +
        '请删除 e2e/.state/accounts.json 后重新运行 global-setup。',
    )
  }
  return accounts
}

export function accountByRole(accounts: AccountsFile, role: TestRole): StoredAccount {
  return accounts[role]
}
