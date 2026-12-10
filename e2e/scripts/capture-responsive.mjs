/**
 * 三视口关键页截图（QA-RUN）。
 * 用法：node scripts/capture-responsive.mjs
 * 输出：screenshots/qa-run/{1440|768|375}-{page}.png 与 responsive-report.json
 *
 * 仅读取 .state/accounts.json 的 token 并调用 API 造一场 2 人活动，
 * 不修改 frontend/backend，也不进入 Playwright 测试计数。
 */
import fs from 'node:fs'
import path from 'node:path'
import { chromium, request } from '@playwright/test'
import { BASE_URL, ACCOUNTS_FILE } from '../support/env.ts'

const accounts = JSON.parse(fs.readFileSync(ACCOUNTS_FILE, 'utf8'))
const OUT_DIR = path.resolve('screenshots/qa-run')
fs.mkdirSync(OUT_DIR, { recursive: true })

const api = await request.newContext({ baseURL: BASE_URL, ignoreHTTPSErrors: true })
const auth = { Authorization: `Bearer ${accounts.organizer.accessToken}` }

const catResp = await api.get('/api/v1/categories?page_size=200&include_inactive=false', { headers: auth })
const cat = (await catResp.json()).data.find((c) => c.is_active)
if (!cat) throw new Error('没有可用分类')

const now = new Date()
const pad = (n) => String(n).padStart(2, '0')
function shanghai(offsetDays, hour) {
  const t = new Date(now.getTime() + 8 * 3600_000 + offsetDays * 86400_000)
  return `${t.getUTCFullYear()}-${pad(t.getUTCMonth() + 1)}-${pad(t.getUTCDate())}T${pad(hour)}:00:00+08:00`
}
const suffix = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`
const title = `QA视口-${suffix}`
const created = await api.post('/api/v1/events', {
  headers: { ...auth, 'Content-Type': 'application/json' },
  data: {
    title,
    description: 'QA-RUN 三视口响应式留证',
    category_id: cat.id,
    start_at: shanghai(5, 10),
    end_at: shanghai(5, 12),
    location: '响应式测试场地',
    capacity: 5,
    registration_deadline: shanghai(4, 10),
  },
})
if (!created.ok()) throw new Error(`create event ${created.status()} ${await created.text()}`)
const event = (await created.json()).data
await api.post(`/api/v1/events/${event.id}/publish`, { headers: auth })
for (const key of ['participant', 'participant2']) {
  const r = await api.post(`/api/v1/events/${event.id}/registrations`, {
    headers: { Authorization: `Bearer ${accounts[key].accessToken}` },
  })
  if (!r.ok()) throw new Error(`register ${key} ${r.status()} ${await r.text()}`)
}

const VIEWPORTS = [
  { name: '1440', width: 1440, height: 900 },
  { name: '768', width: 768, height: 1024 },
  { name: '375', width: 375, height: 812 },
]

const browser = await chromium.launch()
const report = { generatedAt: new Date().toISOString(), event: { id: event.id, title }, viewports: {} }

const pages = [
  { key: 'login', path: '/login', role: null, expect: '登录页' },
  { key: 'events', path: '/events', role: 'participant', expect: '活动列表' },
  { key: 'event-detail', path: `/events/${event.id}`, role: 'participant', expect: '活动详情' },
  { key: 'my-registrations', path: '/my/registrations', role: 'participant', expect: '我的报名' },
  { key: 'roster', path: `/manage/events/${event.id}/registrations`, role: 'organizer', expect: '名单与签到' },
  { key: 'audit', path: '/manage/audit-logs', role: 'admin', expect: '操作日志' },
]

for (const vp of VIEWPORTS) {
  const base = { ignoreHTTPSErrors: true, baseURL: BASE_URL, viewport: { width: vp.width, height: vp.height }, locale: 'zh-CN' }
  const ctxs = {}
  report.viewports[vp.name] = []
  for (const spec of pages) {
    let ctx
    if (spec.role === null) {
      ctx = await browser.newContext(base)
    } else {
      const account = accounts[spec.role]
      ctx = await browser.newContext({
        ...base,
        storageState: {
          cookies: [],
          origins: [{ origin: new URL(BASE_URL).origin, localStorage: [
            { name: 'event-registration.access_token', value: account.accessToken },
            { name: 'event-registration.refresh_token', value: account.refreshToken },
          ] }],
        },
      })
    }
    const page = await ctx.newPage()
    const started = Date.now()
    await page.goto(spec.path, { waitUntil: 'domcontentloaded' })
    await page.waitForTimeout(1200)
    const file = `${vp.name}-${spec.key}.png`
    await page.screenshot({ path: path.join(OUT_DIR, file), fullPage: true })
    const metrics = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      clientWidth: document.documentElement.clientWidth,
      title: document.title,
      bodyText: (document.body.innerText || '').slice(0, 80),
    }))
    let extra = {}
    if (spec.key === 'roster') {
      extra = await page.evaluate(() => {
        const row = document.querySelector('[data-test="registration-table"] .el-table__row')
        const btn = document.querySelector('[data-test="check-in-button"]')
        const exportBtn = document.querySelector('[data-test="export-button"]')
        const vis = (el) => !!el && !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length)
        return { hasTable: !!document.querySelector('[data-test="registration-table"]'), hasRow: !!row, checkInVisible: vis(btn), exportVisible: vis(exportBtn) }
      })
    }
    if (spec.key === 'audit') {
      extra = await page.evaluate(() => {
        const btn = [...document.querySelectorAll('button')].find((b) => b.textContent.trim() === '查询')
        if (!btn) return { queryButton: false }
        const r = btn.getBoundingClientRect()
        const hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)
        // Element Plus 按钮内部是 SPAN，命中子节点也算可点（D-QA-01 复验口径）。
        return { queryButton: true, queryCenterHit: hit ? hit.className : null, queryCenterClickable: !!hit && btn.contains(hit) }
      })
    }
    report.viewports[vp.name].push({
      page: spec.key,
      expected: spec.expect,
      screenshot: file,
      durationMs: Date.now() - started,
      horizontalOverflow: metrics.scrollWidth > metrics.clientWidth + 1,
      ...extra,
    })
    console.log(`[shot] ${vp.name} ${spec.key} overflow=${metrics.scrollWidth > metrics.clientWidth + 1}`, JSON.stringify(extra))
    await ctx.close()
  }
}

fs.writeFileSync(path.join(OUT_DIR, 'responsive-report.json'), JSON.stringify(report, null, 2))
console.log(`[shot] event=${event.id} title=${title}`)
console.log(`[shot] report=${path.join(OUT_DIR, 'responsive-report.json')}`)
await browser.close()
await api.dispose()
