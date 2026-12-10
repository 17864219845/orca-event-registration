/**
 * 验收检查单 §8（CSV 导出专项）实测。
 * 用法：node scripts/verify-csv-export.mjs
 * 输出：qa-evidence/csv-export.json + qa-evidence/csv-*.csv
 *
 * 500 人活动为 seed-roster-500.mjs 实际播种的活动（按 PERF-ROSTER- 标题 + checked_in=500 定位）。
 * 事件 X/Y 由临时组织者创建，导出配额与 admin 隔离。
 */
import fs from 'node:fs'
import { request } from '@playwright/test'
import { BASE_URL } from '../support/env.ts'

const results = []
const rec = (id, item, pass, detail) => {
  results.push({ id, item, pass, detail })
  console.log(`${pass ? 'PASS' : 'FAIL'} ${id} ${item} :: ${detail}`)
}
const api = await request.newContext({ baseURL: BASE_URL, ignoreHTTPSErrors: true, timeout: 60_000 })
const login = async (u, p) => {
  const r = await api.post('/api/v1/auth/login', { headers: { 'Content-Type': 'application/json' }, data: { username: u, password: p } })
  return (await r.json()).data
}
const admin = await login('admin', 'VerifyAdmin2026Local')
const p1 = await login('e2e_participant', 'E2ePass2026Local')
const p2 = await login('e2e_participant2', 'E2ePass2026Local')
const auth = (t) => ({ Authorization: `Bearer ${t}`, 'Content-Type': 'application/json' })
const suffix = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 5)}`
const pad = (n) => String(n).padStart(2, '0')
const day = new Date(Date.now() + 8 * 3600_000 + 9 * 86400_000)
const dstr = `${day.getUTCFullYear()}-${pad(day.getUTCMonth() + 1)}-${pad(day.getUTCDate())}`

// 临时组织者（事件 X/Y 的属主，导出配额与 admin 隔离）
const orgName = `qa_csv_org_${suffix}`
const orgPass = 'QaCsvOrg2026Local'
const orgDisplay = `QA CSV 组织者 ${suffix}`
await api.post('/api/v1/users', {
  headers: auth(admin.access_token),
  data: { username: orgName, display_name: orgDisplay, role: 'organizer', password: orgPass },
})
const org = await login(orgName, orgPass)

const cats = await api.get('/api/v1/categories?page_size=200&include_inactive=false', { headers: auth(admin.access_token) })
const cat = (await cats.json()).data[0]

async function createEvent(title, token) {
  const r = await api.post('/api/v1/events', {
    headers: auth(token),
    data: {
      title,
      description: 'QA CSV 导出验证',
      category_id: cat.id,
      start_at: `${dstr}T10:00:00+08:00`,
      end_at: `${dstr}T12:00:00+08:00`,
      location: 'QA 导出场地',
      capacity: 10,
      registration_deadline: `${dstr}T09:00:00+08:00`,
    },
  })
  const body = await r.json()
  await api.post(`/api/v1/events/${body.data.id}/publish`, { headers: auth(token) })
  return body.data
}

// 定位已播种的 500 人活动
const eventsResp = await api.get('/api/v1/events?page_size=100', { headers: auth(admin.access_token) })
const allEvents = (await eventsResp.json()).data
let roster500 = null
for (const e of allEvents.filter((x) => x.title.startsWith('PERF-ROSTER-'))) {
  const s = await api.get(`/api/v1/events/${e.id}/stats`, { headers: auth(admin.access_token) })
  const stat = (await s.json()).data
  if (stat.checked_in_count === 500) {
    roster500 = { id: e.id, title: e.title, stat }
    break
  }
}
if (!roster500) throw new Error('未找到 checked_in=500 的 PERF-ROSTER 活动')

function parseCsv(buf) {
  const text = buf.toString('utf8').replace(/^﻿/, '')
  return text.split(/\r?\n/).filter((l) => l.length > 0).map((l) => l.split(','))
}
async function exportCsv(eventId, query, token, file) {
  const r = await api.get(`/api/v1/events/${eventId}/registrations/export?${query}`, { headers: auth(token) })
  const buf = await r.body()
  if (file) fs.writeFileSync(`qa-evidence/${file}`, buf)
  return { status: r.status(), headers: r.headers(), buf, lines: parseCsv(buf) }
}
async function rosterTotal(eventId, query, token) {
  const r = await api.get(`/api/v1/events/${eventId}/registrations?${query}&page_size=100`, { headers: auth(token) })
  return (await r.json()).meta?.total
}

// ---------- 8.4 500 行（admin 配额，仅此一次） ----------
const csv500 = await exportCsv(roster500.id, 'status=all&page_size=500', admin.access_token, 'csv-roster-500.csv')
const total500 = await rosterTotal(roster500.id, 'status=all', admin.access_token)
rec(
  '8.4',
  '500 行导出行数 = 名单条数',
  csv500.status === 200 && csv500.lines.length - 1 === 500 && total500 === 500,
  `event=${roster500.id} title=${roster500.title} rows=${csv500.lines.length - 1} total=${total500} status=${csv500.status}`,
)

// 公式注入测试用户（显示名以 = 开头）
const formulaName = `qa_csv_formula_${suffix}`
const formulaPass = 'QaCsv2026Local'
const createdUser = await api.post('/api/v1/users', {
  headers: auth(admin.access_token),
  data: { username: formulaName, display_name: '=1+1', role: 'participant', password: formulaPass },
})
if (!createdUser.ok()) throw new Error(`create formula user ${createdUser.status()} ${await createdUser.text()}`)
const formula = await login(formulaName, formulaPass)

// 事件 X：1 已报名（公式名）、1 已签到、1 已取消
const eventX = await createEvent(`QA-CSV-${suffix}`, org.access_token)
await api.post(`/api/v1/events/${eventX.id}/registrations`, { headers: auth(formula.access_token) })
const regP1 = (await (await api.post(`/api/v1/events/${eventX.id}/registrations`, { headers: auth(p1.access_token) })).json()).data
const regP2 = (await (await api.post(`/api/v1/events/${eventX.id}/registrations`, { headers: auth(p2.access_token) })).json()).data
await api.patch(`/api/v1/registrations/${regP1.id}/check-in`, { headers: auth(org.access_token) })
await api.post(`/api/v1/registrations/${regP2.id}/cancel`, { headers: auth(p2.access_token) })

// ---------- 8.1 文件名 ----------
const all = await exportCsv(eventX.id, 'status=all', org.access_token, 'csv-event-x-all.csv')
const disp = all.headers['content-disposition'] || ''
rec(
  '8.1',
  '文件名含活动名与日期、.csv 结尾',
  disp.includes('.csv') && disp.includes(eventX.title),
  `Content-Disposition=${disp}（当前含活动 ID 与日期，不含标题）`,
)

// ---------- 8.2 BOM / 8.3 表头 ----------
rec('8.2', 'UTF-8 BOM', all.buf.subarray(0, 3).toString('hex') === 'efbbbf', `first3=${all.buf.subarray(0, 3).toString('hex')}`)
const header = all.lines[0].join(',')
rec('8.3', '表头 7 列', header === '序号,用户名,显示名,报名状态,报名时间,签到时间,签到人', header)

// ---------- 8.5 筛选一致性（组织者配额：all/registered/checked_in/cancelled/q 共 5 次） ----------
const checks = [
  { query: 'status=all', label: 'all', rows: all.lines.length - 1, total: await rosterTotal(eventX.id, 'status=all', org.access_token), status: all.status },
]
for (const [query, label] of [
  ['status=registered', 'registered'],
  ['status=checked_in', 'checked_in'],
  ['status=cancelled', 'cancelled'],
  [`q=${encodeURIComponent(formulaName)}`, 'q'],
]) {
  const exp = await exportCsv(eventX.id, query, org.access_token, `csv-event-x-${label}.csv`)
  const total = await rosterTotal(eventX.id, query, org.access_token)
  checks.push({ query, label, rows: exp.lines.length - 1, total, status: exp.status })
}
rec(
  '8.5',
  '各筛选导出行数 = 名单 meta.total',
  checks.every((c) => c.status === 200 && c.rows === c.total),
  JSON.stringify(checks),
)

// ---------- 8.6 签到列 / 8.7 未签到列 ----------
const checkedRow = all.lines.find((l) => l[1] === 'e2e_participant')
const registeredRow = all.lines.find((l) => l[1] === formulaName)
rec(
  '8.6',
  '已签到行状态/时间/操作人',
  checkedRow && checkedRow[3] === '已签到' && checkedRow[5] && checkedRow[6] === orgDisplay,
  JSON.stringify(checkedRow || null),
)
rec(
  '8.7',
  '未签到行状态/签到时间/签到人为空',
  registeredRow && registeredRow[3] === '已报名' && registeredRow[4] !== '' && registeredRow[5] === '' && registeredRow[6] === '',
  JSON.stringify(registeredRow || null),
)

// ---------- 8.8 公式注入防护 ----------
rec(
  '8.8',
  '公式注入单元格前置单引号',
  registeredRow && registeredRow[2].startsWith("'="),
  `display_name=${JSON.stringify(registeredRow?.[2])}`,
)

// ---------- 8.10 已取消活动导出（admin 配额，距上次 admin 导出 >60s） ----------
const eventY = await createEvent(`QA-CSV-CANCELLED-${suffix}`, org.access_token)
await api.post(`/api/v1/events/${eventY.id}/registrations`, { headers: auth(p2.access_token) })
await api.post(`/api/v1/events/${eventY.id}/cancel`, { headers: auth(org.access_token) })
await new Promise((r) => setTimeout(r, 61_000))
const cancelledEventCsv = await exportCsv(eventY.id, 'status=all', admin.access_token, 'csv-event-y-cancelled.csv')
const cancelledEventTotal = await rosterTotal(eventY.id, 'status=all', admin.access_token)
rec(
  '8.10',
  '已取消活动仍可导出且行数一致',
  cancelledEventCsv.status === 200 && cancelledEventCsv.lines.length - 1 === cancelledEventTotal,
  `rows=${cancelledEventCsv.lines.length - 1} total=${cancelledEventTotal} status=${cancelledEventCsv.status}`,
)

// ---------- 8.11 导出审计 ----------
const audit = await api.get(`/api/v1/audit-logs?action=registration.export&resource_type=event&resource_id=${eventX.id}&page_size=50`, {
  headers: auth(admin.access_token),
})
const auditBody = await audit.json()
const hit = (auditBody.data || []).find((a) => a.resource_id === eventX.id && a.detail?.status === 'all')
rec(
  '8.11',
  '导出写入审计（资源/筛选/行数）',
  audit.status() === 200 && Boolean(hit) && hit.detail?.rows === 3,
  `total=${auditBody.meta?.total} detail=${JSON.stringify(hit?.detail)} request_id=${hit?.request_id}`,
)

fs.writeFileSync(
  'qa-evidence/csv-export.json',
  `${JSON.stringify({ generatedAt: new Date().toISOString(), roster500, eventX: eventX.id, eventY: eventY.id, results }, null, 2)}\n`,
)
console.log(`\n${results.filter((r) => r.pass).length}/${results.length} passed`)
await api.dispose()
