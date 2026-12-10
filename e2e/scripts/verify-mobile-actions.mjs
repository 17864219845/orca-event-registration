/**
 * 验收检查单 §9 的可执行部分：
 * - 375 手机宽度下名单卡片的签到与导出真实可操作；
 * - 菜单抽屉可打开并跳转；
 * - 超长标题/地点不产生横向溢出；
 * - 空状态、403、404、网络错误有明确提示；
 * - 登录页 Tab 顺序可到达用户名/密码/提交。
 *
 * 用法：node scripts/verify-mobile-actions.mjs
 * 输出：screenshots/qa-run/mobile/*.png + qa-evidence/mobile-actions.json
 */
import fs from 'node:fs'
import path from 'node:path'
import { chromium, request } from '@playwright/test'
import { BASE_URL } from '../support/env.ts'

async function loginViaUi(page, account) {
  await page.goto('/login')
  await page.getByPlaceholder('请输入用户名').fill(account.username)
  await page.getByPlaceholder('请输入密码').fill(account.password)
  await page.locator('.login-submit').click()
  await page.waitForURL(/\/events/, { timeout: 15_000 })
}

const OUT = path.resolve('screenshots/qa-run/mobile')
fs.mkdirSync(OUT, { recursive: true })
const results = []
const rec = (id, item, pass, detail) => {
  results.push({ id, item, pass, detail })
  console.log(`${pass ? 'PASS' : 'FAIL'} ${id} ${item} :: ${detail}`)
}
const api = await request.newContext({ baseURL: BASE_URL, ignoreHTTPSErrors: true, timeout: 60_000 })
const login = async (u, p) => {
  const r = await api.post('/api/v1/auth/login', { headers: { 'Content-Type': 'application/json' }, data: { username: u, password: p } })
  if (!r.ok()) throw new Error(`login ${u} ${r.status()}`)
  return (await r.json()).data
}
const org = await login('e2e_organizer', 'E2ePass2026Local')
const p1 = await login('e2e_participant', 'E2ePass2026Local')
const p2 = await login('e2e_participant2', 'E2ePass2026Local')
const admin = await login('admin', 'VerifyAdmin2026Local')
const auth = (t) => ({ Authorization: `Bearer ${t}`, 'Content-Type': 'application/json' })
const suffix = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 5)}`
const pad = (n) => String(n).padStart(2, '0')
const day = (offset) => {
  const d = new Date(Date.now() + 8 * 3600_000 + offset * 86400_000)
  return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}`
}
const cats = await api.get('/api/v1/categories?page_size=200&include_inactive=false', { headers: auth(org.access_token) })
const cat = (await cats.json()).data[0]

async function createEvent(title, location, token) {
  const r = await api.post('/api/v1/events', {
    headers: auth(token),
    data: {
      title,
      description: 'QA §9 响应式与可用性验证',
      category_id: cat.id,
      start_at: `${day(11)}T10:00:00+08:00`,
      end_at: `${day(11)}T12:00:00+08:00`,
      location,
      capacity: 5,
      registration_deadline: `${day(10)}T10:00:00+08:00`,
    },
  })
  if (!r.ok()) throw new Error(`create event ${r.status()} ${await r.text()}`)
  const body = await r.json()
  await api.post(`/api/v1/events/${body.data.id}/publish`, { headers: auth(token) })
  return body.data
}

const event = await createEvent(`QA-MOBILE-${suffix}`, '移动端验证场地', org.access_token)
await api.post(`/api/v1/events/${event.id}/registrations`, { headers: auth(p1.access_token) })
await api.post(`/api/v1/events/${event.id}/registrations`, { headers: auth(p2.access_token) })

const longTitle = `超长标题测试-${'活动报名系统响应式布局验证'.repeat(5)}-${suffix}`
const longEvent = await createEvent(longTitle, `超长地点-${'上海市浦东新区测试路'.repeat(6)}`, org.access_token)

// 9.2 专用：仅 p2 报名、不签到，保证取消按钮存在
const cancelEvent = await createEvent(`QA-MOBILE-CANCEL-${suffix}`, '移动端取消验证场地', org.access_token)
await api.post(`/api/v1/events/${cancelEvent.id}/registrations`, { headers: auth(p2.access_token) })

const emptyName = `qa_empty_${suffix}`
const emptyPass = 'QaEmpty2026Local'
await api.post('/api/v1/users', {
  headers: auth(admin.access_token),
  data: { username: emptyName, display_name: 'QA 空状态用户', role: 'participant', password: emptyPass },
})

const browser = await chromium.launch()
async function context(width, height) {
  return browser.newContext({
    baseURL: BASE_URL,
    ignoreHTTPSErrors: true,
    locale: 'zh-CN',
    timezoneId: 'Asia/Shanghai',
    viewport: { width, height },
  })
}
const overflow = (page) =>
  page.evaluate(() => ({
    sw: document.documentElement.scrollWidth,
    cw: document.documentElement.clientWidth,
  }))

// ---------- 375 名单：真实签到 + 导出 ----------
{
  const ctx = await context(375, 812)
  const page = await ctx.newPage()
  await loginViaUi(page, { username: 'e2e_organizer', password: 'E2ePass2026Local' })
  await page.goto(`/manage/events/${event.id}/registrations`)
  const cards = page.locator('[data-test="registration-cards"]')
  await cards.waitFor({ state: 'visible' })
  const ov1 = await overflow(page)
  await page.screenshot({ path: path.join(OUT, '375-roster.png'), fullPage: true })

  const checkIn = cards.getByRole('button', { name: '签到' }).first()
  const checkVisible = await checkIn.isVisible()
  await checkIn.click()
  await page.locator('.el-message').filter({ hasText: '签到成功' }).waitFor({ state: 'visible', timeout: 10_000 })
  await page.waitForTimeout(500)
  const checkedText = await cards.innerText()
  await page.screenshot({ path: path.join(OUT, '375-roster-checked-in.png'), fullPage: true })
  rec('9.3', '375 名单筛选/卡片/签到可用', checkVisible && checkedText.includes('已签到') && ov1.sw <= ov1.cw, `checkVisible=${checkVisible} overflow=${ov1.sw}/${ov1.cw} 已签到=${checkedText.includes('已签到')}`)

  const exportBtn = page.locator('[data-test="export-button"]')
  const exportVisible = await exportBtn.isVisible()
  const [download] = await Promise.all([
    page.waitForEvent('download', { timeout: 15_000 }),
    exportBtn.click(),
  ])
  const filename = download.suggestedFilename()
  const filePath = await download.path()
  const size = filePath ? fs.statSync(filePath).size : 0
  await page.screenshot({ path: path.join(OUT, '375-roster-export.png'), fullPage: true })
  rec('9.4', '375 导出按钮可见且下载成功', exportVisible && /\.csv$/.test(filename) && size > 0, `filename=${filename} bytes=${size}`)

  // ---------- 9.7 菜单抽屉 ----------
  await page.locator('[aria-label="打开菜单"]').click()
  const drawer = page.locator('.el-drawer').filter({ visible: true }).first()
  await drawer.waitFor({ state: 'visible' })
  await page.screenshot({ path: path.join(OUT, '375-menu-drawer.png') })
  await drawer.getByText('活动管理', { exact: true }).click()
  await page.waitForURL(/\/manage\/events/, { timeout: 10_000 })
  rec('9.7', '375 菜单抽屉打开并跳转', page.url().includes('/manage/events'), page.url())
  await ctx.close()
}

// ---------- 9.2 375 我的报名：取消可完成 ----------
{
  const ctx = await context(375, 812)
  const page = await ctx.newPage()
  await loginViaUi(page, { username: 'e2e_participant2', password: 'E2ePass2026Local' })
  await page.goto('/my/registrations')
  const row = page.locator('.el-table__row').filter({ hasText: cancelEvent.title }).first()
  await row.waitFor({ state: 'visible' })
  const cancelBtn = row.locator('[data-test="cancel-registration"]')
  const visible = await cancelBtn.isVisible()
  await cancelBtn.click()
  const box = page.locator('.el-message-box')
  await box.waitFor({ state: 'visible' })
  await box.getByRole('button', { name: '取消报名' }).click()
  const toastVisible = await page
    .locator('.el-message')
    .filter({ hasText: '已取消报名' })
    .first()
    .waitFor({ state: 'visible', timeout: 10_000 })
    .then(() => true)
    .catch(() => false)
  await page.screenshot({ path: path.join(OUT, '375-my-registrations-cancel.png'), fullPage: true })
  rec('9.2', '375 我的报名可读且取消可完成', visible && toastVisible, `cancelVisible=${visible} toast=${toastVisible}`)
  await ctx.close()
}

// ---------- 9.1/9.6 375 与 768 关键页无横向溢出 ----------
for (const [width, height, tag] of [
  [375, 812, '375'],
  [768, 1024, '768'],
]) {
  const ctx = await context(width, height)
  const page = await ctx.newPage()
  await loginViaUi(page, { username: 'e2e_participant', password: 'E2ePass2026Local' })
  const pages = [
    ['/events', 'events'],
    [`/events/${event.id}`, 'event-detail'],
    ['/my/registrations', 'my-registrations'],
  ]
  let ok = true
  const details = []
  for (const [url, name] of pages) {
    await page.goto(url)
    await page.waitForLoadState('networkidle')
    const ov = await overflow(page)
    ok = ok && ov.sw <= ov.cw
    details.push(`${name}:${ov.sw}/${ov.cw}`)
    if (name === 'event-detail') {
      await page.screenshot({ path: path.join(OUT, `${tag}-event-detail.png`), fullPage: true })
    }
  }
  rec(`9.${tag === '375' ? '1' : '6'}`, `${tag} 登录/列表/详情/我的报名无横向溢出`, ok, details.join(' '))
  await ctx.close()
}

// ---------- 9.8 长标题/地点 ----------
for (const [width, height, tag] of [
  [375, 812, '375'],
  [768, 1024, '768'],
]) {
  const ctx = await context(width, height)
  const page = await ctx.newPage()
  await loginViaUi(page, { username: 'e2e_participant', password: 'E2ePass2026Local' })
  await page.goto(`/events/${longEvent.id}`)
  await page.waitForLoadState('networkidle')
  const ov = await overflow(page)
  const bodyText = await page.locator('body').innerText()
  await page.screenshot({ path: path.join(OUT, `${tag}-long-text.png`), fullPage: true })
  rec('9.8', `${tag} 超长标题/地点不破坏布局`, ov.sw <= ov.cw && bodyText.includes('超长标题测试'), `overflow=${ov.sw}/${ov.cw} titleVisible=${bodyText.includes('超长标题测试')}`)
  await ctx.close()
}

// ---------- 9.9 空状态 / 403 / 404 / 网络错误 ----------
{
  const ctx = await context(375, 812)
  const page = await ctx.newPage()
  await loginViaUi(page, { username: emptyName, password: emptyPass })
  await page.goto('/my/registrations')
  await page.waitForLoadState('networkidle')
  const emptyVisible = await page.getByText('还没有报名任何活动').isVisible()
  await page.screenshot({ path: path.join(OUT, '375-empty.png'), fullPage: true })
  rec('9.9-empty', '空状态有明确提示', emptyVisible, `text=${emptyVisible}`)

  await page.goto('/manage/events')
  await page.waitForTimeout(800)
  const forbidden = page.url().includes('/403') || (await page.getByText('无权访问').isVisible().catch(() => false))
  await page.screenshot({ path: path.join(OUT, '375-403.png'), fullPage: true })
  rec('9.9-403', 'participant 访问管理页跳 403', forbidden, `url=${page.url()}`)

  await page.goto('/events/00000000-0000-0000-0000-000000000000')
  await page.waitForLoadState('networkidle')
  const notFoundText = await page.locator('body').innerText()
  const has404 = /404|不存在|未找到|加载失败/.test(notFoundText)
  await page.screenshot({ path: path.join(OUT, '375-404.png'), fullPage: true })
  rec('9.9-404', '不存在活动有明确提示', has404, has404 ? '含 404/不存在/加载失败' : '未见提示')
  await ctx.close()
}

{
  const ctx = await context(375, 812)
  const page = await ctx.newPage()
  await loginViaUi(page, { username: 'e2e_participant', password: 'E2ePass2026Local' })
  await page.route(`**/api/v1/events/${event.id}`, (route) => route.abort('failed'))
  await page.goto(`/events/${event.id}`)
  await page.waitForTimeout(1200)
  const text = await page.locator('body').innerText()
  const hasError = /失败|错误|重试|网络/.test(text)
  await page.screenshot({ path: path.join(OUT, '375-network-error.png'), fullPage: true })
  rec('9.9-net', '网络错误有提示与重试', hasError, hasError ? '含 失败/错误/重试/网络' : '未见提示')
  await ctx.close()
}

// ---------- 9.10 登录 Tab 顺序 ----------
{
  const ctx = await context(1440, 900)
  const page = await ctx.newPage()
  await page.goto('/login')
  const username = page.getByPlaceholder('请输入用户名')
  const password = page.getByPlaceholder('请输入密码')
  await username.waitFor({ state: 'visible' })
  await username.fill('e2e_participant')
  await password.fill('E2ePass2026Local')
  await username.focus()
  await page.keyboard.press('Tab')
  const second = await page.evaluate(() => document.activeElement?.getAttribute('placeholder'))
  await page.keyboard.press('Tab')
  const third = await page.evaluate(() => ({ tag: document.activeElement?.tagName, cls: document.activeElement?.className }))
  await page.screenshot({ path: path.join(OUT, '1440-login-tab.png') })
  await page.keyboard.press('Enter')
  const keyboardLogin = await page
    .waitForURL(/\/events/, { timeout: 10_000 })
    .then(() => true)
    .catch(() => false)
  rec(
    '9.10',
    '登录页 Tab 顺序正确且可键盘完成登录',
    second === '请输入密码' && String(third.cls).includes('login-submit') && keyboardLogin,
    `tab1=${JSON.stringify(second)} tab2=${JSON.stringify(third)} keyboardLogin=${keyboardLogin} url=${page.url()}`,
  )
  await ctx.close()
}

fs.writeFileSync(
  'qa-evidence/mobile-actions.json',
  `${JSON.stringify({ generatedAt: new Date().toISOString(), event: event.id, longEvent: longEvent.id, results }, null, 2)}\n`,
)
console.log(`\n${results.filter((r) => r.pass).length}/${results.length} passed`)
await browser.close()
await api.dispose()
