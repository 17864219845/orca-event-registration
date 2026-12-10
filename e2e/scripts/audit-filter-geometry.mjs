/**
 * D-QA-01 复验脚本：在 1440 / 768 / 375 三档宽度下测量审计页
 * 「查询」按钮与日期范围控件是否重叠，并用 elementFromPoint 验证按钮中心
 * 是否真正可点。输出 JSON + 三张截图到 e2e/qa-evidence/。
 *
 * 运行（栈已启动）：
 *   BASE_URL=https://localhost node scripts/audit-filter-geometry.mjs
 */
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from '@playwright/test'

const BASE_URL = (process.env.BASE_URL || 'https://localhost').replace(/\/+$/, '')
const E2E_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const ACCOUNTS_FILE = path.join(E2E_ROOT, '.state', 'accounts.json')
const EVIDENCE_DIR = path.join(E2E_ROOT, 'qa-evidence')
const ACCESS_TOKEN_KEY = 'event-registration.access_token'
const REFRESH_TOKEN_KEY = 'event-registration.refresh_token'

if (!fs.existsSync(ACCOUNTS_FILE)) {
  throw new Error(`未找到 ${ACCOUNTS_FILE}，请先运行一次 Playwright 的 global-setup。`)
}
const accounts = JSON.parse(fs.readFileSync(ACCOUNTS_FILE, 'utf8'))
const origin = new URL(BASE_URL).origin
const viewports = [
  { name: '1440', width: 1440, height: 900 },
  { name: '768', width: 768, height: 1024 },
  { name: '375', width: 375, height: 812 },
]

const browser = await chromium.launch()
const results = []

try {
  for (const viewport of viewports) {
    const context = await browser.newContext({
      baseURL: BASE_URL,
      ignoreHTTPSErrors: true,
      locale: 'zh-CN',
      timezoneId: 'Asia/Shanghai',
      viewport: { width: viewport.width, height: viewport.height },
      storageState: {
        cookies: [],
        origins: [
          {
            origin,
            localStorage: [
              { name: ACCESS_TOKEN_KEY, value: accounts.admin.accessToken },
              { name: REFRESH_TOKEN_KEY, value: accounts.admin.refreshToken },
            ],
          },
        ],
      },
    })
    const page = await context.newPage()
    await page.goto('/manage/audit-logs')
    await page.locator('[data-test="audit-table"]').waitFor({ timeout: 15_000 })

    const button = page.locator('[data-test="audit-query"]')
    const range = page.locator('.filter-bar__range')
    await button.waitFor({ state: 'visible' })
    const [buttonBox, rangeBox] = await Promise.all([
      button.boundingBox(),
      range.boundingBox(),
    ])
    if (!buttonBox || !rangeBox) throw new Error(`${viewport.name}: 控件未渲染出几何信息`)

    const overlapWidth = Math.max(
      0,
      Math.min(buttonBox.x + buttonBox.width, rangeBox.x + rangeBox.width) -
        Math.max(buttonBox.x, rangeBox.x),
    )
    const overlapHeight = Math.max(
      0,
      Math.min(buttonBox.y + buttonBox.height, rangeBox.y + rangeBox.height) -
        Math.max(buttonBox.y, rangeBox.y),
    )
    const hit = await page.evaluate(
      ({ x, y }) => {
        const element = document.elementFromPoint(x, y)
        return {
          tag: element?.tagName ?? null,
          className:
            typeof element?.className === 'string' ? element.className : null,
          insideQueryButton: Boolean(
            element?.closest?.('[data-test="audit-query"]'),
          ),
        }
      },
      {
        x: buttonBox.x + buttonBox.width / 2,
        y: buttonBox.y + buttonBox.height / 2,
      },
    )

    // 真实点击一次，确认筛选没有异常，且按钮处于可用状态。
    await button.click({ timeout: 5_000 })
    const buttonDisabled = await button.isDisabled()
    const noHorizontalOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth <= document.documentElement.clientWidth,
    )

    const screenshot = path.join(EVIDENCE_DIR, `audit-fix-${viewport.name}.png`)
    await page.screenshot({ path: screenshot, fullPage: true })
    results.push({
      viewport: `${viewport.width}x${viewport.height}`,
      buttonBox,
      rangeBox,
      overlapPx: { width: overlapWidth, height: overlapHeight },
      clickableAtCenter: hit.insideQueryButton,
      elementAtCenter: hit,
      clickSucceeded: true,
      buttonDisabled,
      noHorizontalOverflow,
      screenshot: path.relative(E2E_ROOT, screenshot).replaceAll('\\', '/'),
    })
    await context.close()
  }
} finally {
  await browser.close()
}

const output = {
  baseURL: BASE_URL,
  generatedAt: new Date().toISOString(),
  defect: 'D-QA-01',
  results,
}
const report = path.join(EVIDENCE_DIR, 'audit-filter-geometry.json')
fs.writeFileSync(report, `${JSON.stringify(output, null, 2)}\n`)
console.log(JSON.stringify(output, null, 2))
