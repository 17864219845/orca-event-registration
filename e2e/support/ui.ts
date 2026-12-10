/**
 * UI 交互辅助：会话注入、登录、Element Plus 表单/日期选择器与 CSV 解析。
 *
 * 前端目前只有 `data-test` 与稳定文案，没有 data-testid；本文件集中封装
 * 这些定位方式，便于后续前端补选择器时只改一处。
 */
import fs from 'node:fs'
import type { Browser, BrowserContext, BrowserContextOptions, Page } from '@playwright/test'
import { expect, type Locator } from '@playwright/test'
import { BASE_URL } from './env'
import type { StoredAccount } from './accounts'

export const ACCESS_TOKEN_KEY = 'event-registration.access_token'
export const REFRESH_TOKEN_KEY = 'event-registration.refresh_token'

function baseContextOptions(): BrowserContextOptions {
  return {
    baseURL: BASE_URL,
    ignoreHTTPSErrors: true,
    locale: 'zh-CN',
    timezoneId: 'Asia/Shanghai',
    viewport: { width: 1440, height: 900 },
  }
}

/**
 * 会话注入的 origin。
 *
 * compose 的 8080 会把所有请求 301 到 https，因此 BASE_URL 写成 http://localhost
 * 时页面实际运行在 https://localhost。只注入 http origin 会导致 token 读不到，
 * 这里同时覆盖裸 http 对应的 https 入口（仅默认 80/443 端口场景）。
 */
function storageOrigins(): string[] {
  const url = new URL(BASE_URL)
  const origins = [url.origin]
  if (url.protocol === 'http:' && (url.port === '' || url.port === '80')) {
    origins.push(`https://${url.hostname}`)
  }
  return origins
}

/** 用 global-setup 保存的 token 注入 localStorage，跳过登录限流。 */
export async function newAccountContext(
  browser: Browser,
  account: StoredAccount,
): Promise<BrowserContext> {
  const localStorage = [
    { name: ACCESS_TOKEN_KEY, value: account.accessToken },
    { name: REFRESH_TOKEN_KEY, value: account.refreshToken },
  ]
  return browser.newContext({
    ...baseContextOptions(),
    storageState: {
      cookies: [],
      origins: storageOrigins().map((origin) => ({ origin, localStorage })),
    },
  })
}

/** 匿名上下文，用于管理员真实 UI 登录流程。 */
export async function newAnonymousContext(browser: Browser): Promise<BrowserContext> {
  return browser.newContext(baseContextOptions())
}

export async function loginViaUi(
  page: Page,
  account: Pick<StoredAccount, 'username' | 'password'>,
): Promise<void> {
  await page.goto('/login')
  await page.getByPlaceholder('请输入用户名').fill(account.username)
  await page.getByPlaceholder('请输入密码').fill(account.password)
  await page.locator('.login-submit').click()
  await expect(page).not.toHaveURL(/\/login/)
  await expect(page).toHaveURL(/\/events/)
}

export function formItem(page: Page, label: string): Locator {
  return page
    .locator('.el-form-item')
    .filter({ has: page.locator('.el-form-item__label', { hasText: label }) })
    .first()
}

/**
 * Element Plus 日期时间选择器：
 * 直接键入显示格式后回车；若组件未提交，再按 Tab 触发 change。
 */
export async function fillDateTime(
  page: Page,
  placeholder: string,
  value: string,
): Promise<void> {
  const input = page.getByPlaceholder(placeholder)
  await input.click()
  await input.fill(value)
  await input.press('Enter')
  await page.waitForTimeout(150)
  if ((await input.inputValue()) !== value) {
    await input.press('Tab')
    await page.waitForTimeout(150)
  }
  await expect(input).toHaveValue(value)
}

export async function selectFormOption(
  page: Page,
  label: string,
  optionText: string,
): Promise<void> {
  const item = formItem(page, label)
  await item.locator('.el-select').click()
  const dropdown = page.locator('.el-select-dropdown:visible').last()
  await expect(dropdown).toBeVisible()
  await dropdown
    .locator('.el-select-dropdown__item')
    .filter({ hasText: optionText })
    .first()
    .click()
}

export function toast(page: Page, text: string): Locator {
  return page.locator('.el-message').filter({ hasText: text })
}

export async function expectToast(page: Page, text: string): Promise<void> {
  await expect(toast(page, text).first()).toBeVisible()
}

/**
 * 下载并读取 CSV 文本。调用方先点击会触发下载的按钮。
 */
export async function downloadCsv(
  page: Page,
  trigger: () => Promise<void>,
): Promise<{ filename: string; content: string }> {
  const downloadPromise = page.waitForEvent('download')
  await trigger()
  const download = await downloadPromise
  const filePath = await download.path()
  if (!filePath) throw new Error('浏览器未提供下载文件路径（可能被下载策略拦截）。')
  return {
    filename: download.suggestedFilename(),
    content: fs.readFileSync(filePath, 'utf8'),
  }
}

/**
 * 最小 RFC 4180 解析器，支持引号、逗号与 CRLF。
 * 后端 CSV 只有一个表头与简单字段，不引入第三方依赖。
 */
export function parseCsv(input: string): string[][] {
  const rows: string[][] = []
  let row: string[] = []
  let field = ''
  let inQuotes = false

  for (let index = 0; index < input.length; index += 1) {
    const char = input[index]
    if (inQuotes) {
      if (char === '"') {
        if (input[index + 1] === '"') {
          field += '"'
          index += 1
        } else {
          inQuotes = false
        }
      } else {
        field += char
      }
      continue
    }

    if (char === '"') {
      inQuotes = true
    } else if (char === ',') {
      row.push(field)
      field = ''
    } else if (char === '\n') {
      row.push(field)
      rows.push(row)
      row = []
      field = ''
    } else if (char !== '\r') {
      field += char
    }
  }

  if (field.length > 0 || row.length > 0) {
    row.push(field)
    rows.push(row)
  }
  return rows
}
