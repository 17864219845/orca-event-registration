/**
 * 权限矩阵（acceptance-checklist §7）实测脚本。
 * 用法：node scripts/verify-permission-matrix.mjs
 * 输出：qa-evidence/permission-matrix.json + stdout 表。
 * 只创建一次性测试数据，不删除内置账号/活动。
 */
import fs from 'node:fs'
import { request } from '@playwright/test'
import { BASE_URL, ACCOUNTS_FILE } from '../support/env.ts'

const accounts = JSON.parse(fs.readFileSync(ACCOUNTS_FILE, 'utf8'))
const api = await request.newContext({ baseURL: BASE_URL, ignoreHTTPSErrors: true, timeout: 30_000 })
const suffix = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 5)}`
const results = []

function record(id, label, actual, expected, detail = '') {
  const exp = Array.isArray(expected) ? expected : [expected]
  const ok = exp.includes(actual)
  results.push({ id, label, expected: exp.join('/'), actual, ok, detail })
  console.log(`${ok ? 'PASS' : 'FAIL'} ${id} ${label}: ${actual} (期望 ${exp.join('/')})${detail ? ' ' + detail : ''}`)
}

async function login(username, password) {
  const r = await api.post('/api/v1/auth/login', {
    headers: { 'Content-Type': 'application/json' },
    data: { username, password },
  })
  return { status: r.status(), body: await r.json().catch(() => null) }
}

// 账号：admin / O1 / P 用已登录快照，O2 现场创建。
const admin = accounts.admin
const o1 = accounts.organizer
const p = accounts.participant
const o2Name = `qa_org2_${suffix}`
const o2Pass = 'QaPerm2026Local'
const createdO2 = await api.post('/api/v1/users', {
  headers: { Authorization: `Bearer ${admin.accessToken}`, 'Content-Type': 'application/json' },
  data: { username: o2Name, display_name: `QA O2 ${suffix}`, role: 'organizer', password: o2Pass },
})
let o2user = createdO2.status() === 201 ? (await createdO2.json()).data : null
if (!o2user) {
  const found = await api.get(`/api/v1/users?q=${encodeURIComponent(o2Name)}&page_size=10`, {
    headers: { Authorization: `Bearer ${admin.accessToken}` },
  })
  o2user = (await found.json()).data.find((u) => u.username === o2Name)
}
const o2login = await login(o2Name, o2Pass)
if (o2login.status !== 200) throw new Error(`O2 登录失败 ${o2login.status}`)
const tokens = {
  admin: admin.accessToken,
  o1: o1.accessToken,
  o2: o2login.body.data.access_token,
  p: p.accessToken,
}

async function call(method, path, key, data) {
  const headers = { Authorization: `Bearer ${tokens[key]}` }
  if (data !== undefined) headers['Content-Type'] = 'application/json'
  const r = await api.fetch(`/api/v1${path}`, { method, headers, data })
  let body = null
  try {
    body = await r.json()
  } catch {
    // CSV/空响应
  }
  return { status: r.status(), body }
}

// ---------- 7.1 认证 ----------
for (const key of ['admin', 'o1', 'o2', 'p']) {
  record('7.1', `GET /auth/me ${key}`, (await call('GET', '/auth/me', key)).status, 200)
}
record('7.1', '登录 organizer', (await login(o1.username, o1.password)).status, 200)
record('7.1', '登录 participant', (await login(p.username, p.password)).status, 200)

// ---------- 7.2/7.3 用户 ----------
record('7.2', 'GET /users admin', (await call('GET', '/users', 'admin')).status, 200)
for (const key of ['o1', 'o2', 'p']) {
  record('7.2', `GET /users ${key}`, (await call('GET', '/users', key)).status, 403)
}
record('7.2', 'GET /users/{id} admin', (await call('GET', `/users/${p.id}`, 'admin')).status, 200)
for (const key of ['o1', 'p']) {
  record('7.2', `GET /users/{id} ${key}`, (await call('GET', `/users/${p.id}`, key)).status, 403)
}
const tempName = `qa_temp_${suffix}`
const tempUser = await call('POST', '/users', 'admin', {
  username: tempName,
  display_name: `QA Temp ${suffix}`,
  role: 'participant',
  password: 'QaTemp2026Local',
})
record('7.3', 'POST /users admin', tempUser.status, [200, 201])
for (const key of ['o1', 'p']) {
  record(
    '7.3',
    `POST /users ${key}`,
    (
      await call('POST', '/users', key, {
        username: `x_${key}_${suffix}`,
        display_name: 'x',
        role: 'participant',
        password: 'QaTemp2026Local',
      })
    ).status,
    403,
  )
}
record('7.3', 'PATCH /users/{id} admin', (await call('PATCH', `/users/${tempUser.body.data.id}`, 'admin', { display_name: `QA Temp2 ${suffix}` })).status, 200)
for (const key of ['o1', 'p']) {
  record('7.3', `DELETE /users/{id} ${key}`, (await call('DELETE', `/users/${tempUser.body.data.id}`, key)).status, 403)
}
record('7.3', 'DELETE /users/{id} admin', (await call('DELETE', `/users/${tempUser.body.data.id}`, 'admin')).status, [200, 204])

// ---------- 7.4/7.5 分类 ----------
const catsAll = await call('GET', '/categories?page_size=200&include_inactive=true', 'admin')
const catsPub = await call('GET', '/categories?page_size=200', 'p')
record('7.4', 'GET /categories admin', catsAll.status, 200)
record('7.4', 'GET /categories participant', catsPub.status, 200)
const cat = (catsAll.body.data || []).find((c) => c.is_active) || (catsPub.body.data || [])[0]
const inactiveCat = await call('POST', '/categories', 'admin', {
  name: `QA停用-${suffix}`,
  description: '',
  sort_order: 0,
  is_active: true,
})
record('7.5', 'POST /categories admin', inactiveCat.status, [200, 201])
const inactiveId = inactiveCat.body?.data?.id
if (inactiveId) {
  record('7.5', 'PATCH /categories admin', (await call('PATCH', `/categories/${inactiveId}`, 'admin', { is_active: false })).status, 200)
  for (const key of ['o1', 'p']) {
    record('7.5', `POST /categories ${key}`, (await call('POST', '/categories', key, { name: `x-${key}-${suffix}`, description: '', sort_order: 0, is_active: true })).status, 403)
  }
  record('7.5', 'DELETE /categories admin', (await call('DELETE', `/categories/${inactiveId}`, 'admin')).status, [200, 204])
}

// ---------- 活动数据 ----------
const pad = (n) => String(n).padStart(2, '0')
function sh(days, hour) {
  const t = new Date(Date.now() + 8 * 3600_000 + days * 86400_000)
  return `${t.getUTCFullYear()}-${pad(t.getUTCMonth() + 1)}-${pad(t.getUTCDate())}T${pad(hour)}:00:00+08:00`
}
async function createEvent(key, title, extra = {}) {
  const r = await call('POST', '/events', key, {
    title,
    description: '权限矩阵',
    category_id: cat.id,
    start_at: sh(5, 10),
    end_at: sh(5, 12),
    location: 'QA',
    capacity: 10,
    registration_deadline: sh(4, 10),
    ...extra,
  })
  if (!r.body?.data) throw new Error(`create event ${key} ${r.status} ${JSON.stringify(r.body)}`)
  return r.body.data
}

const e1 = await createEvent('o1', `PERM-E1-${suffix}`)
record('7.11', 'publish E1 by O1', (await call('POST', `/events/${e1.id}/publish`, 'o1')).status, 200)
const e2 = await createEvent('o2', `PERM-E2-${suffix}`)
await call('POST', `/events/${e2.id}/publish`, 'o2')
const draftA = await createEvent('o1', `PERM-DRAFT-A-${suffix}`)
const draftB = await createEvent('o1', `PERM-DRAFT-B-${suffix}`)
const draftC = await createEvent('o1', `PERM-DRAFT-C-${suffix}`)
const o2Draft = await createEvent('o2', `PERM-DRAFT-O2-${suffix}`)
const eCancel = await createEvent('o1', `PERM-CANCEL-${suffix}`)
await call('POST', `/events/${eCancel.id}/publish`, 'o1')

// 7.6 列表范围
const listAdmin = (await call('GET', '/events?page_size=200', 'admin')).body?.data || []
const listO1 = (await call('GET', '/events?page_size=200', 'o1')).body?.data || []
const listP = (await call('GET', '/events?page_size=200', 'p')).body?.data || []
const ids = (arr) => new Set(arr.map((e) => e.id))
const idA = ids(listAdmin)
const idO1 = ids(listO1)
const idP = ids(listP)
record('7.6', 'admin 可见草稿', idA.has(draftA.id) ? 1 : 0, 1)
record('7.6', 'O1 可见本人草稿', idO1.has(draftA.id) ? 1 : 0, 1)
record('7.6', 'O1 可见他人已发布', idO1.has(e2.id) ? 1 : 0, 1)
record('7.6', 'O1 不可见他人草稿', idO1.has(o2Draft.id) ? 1 : 0, 0)
record('7.6', 'participant 可见已发布 E1/E2', idP.has(e1.id) && idP.has(e2.id) ? 1 : 0, 1)
record('7.6', 'participant 不可见草稿', idP.has(draftA.id) || idP.has(o2Draft.id) ? 1 : 0, 0)

// 7.7 详情
record('7.7', 'O1 看本人草稿', (await call('GET', `/events/${draftA.id}`, 'o1')).status, 200)
record('7.7', 'O1 看他人已发布', (await call('GET', `/events/${e2.id}`, 'o1')).status, 200)
record('7.7', 'participant 看已发布', (await call('GET', `/events/${e1.id}`, 'p')).status, 200)

// 7.8 创建活动
for (const key of ['admin', 'o1', 'o2']) {
  const e = await createEvent(key, `PERM-CREATE-${key}-${suffix}`)
  record('7.8', `POST /events ${key}`, e ? 201 : 0, 201)
}
record(
  '7.8',
  'POST /events participant',
  (
    await call('POST', '/events', 'p', {
      title: `x-${suffix}`,
      description: '',
      category_id: cat.id,
      start_at: sh(5, 10),
      end_at: sh(5, 12),
      location: 'QA',
      capacity: 5,
      registration_deadline: sh(4, 10),
    })
  ).status,
  403,
)

// 7.9 编辑
record('7.9', 'PATCH 本人活动 O1', (await call('PATCH', `/events/${e1.id}`, 'o1', { title: `${e1.title}-edit` })).status, 200)
record('7.9', 'PATCH 他人活动 O2->E1', (await call('PATCH', `/events/${e1.id}`, 'o2', { title: 'hack' })).status, 403)
record('7.9', 'PATCH participant', (await call('PATCH', `/events/${e1.id}`, 'p', { title: 'hack' })).status, 403)
record('7.9', 'PATCH admin', (await call('PATCH', `/events/${e2.id}`, 'admin', { capacity: 11 })).status, 200)

// 7.10 删除草稿
record('7.10', 'DELETE 本人草稿 O1', (await call('DELETE', `/events/${draftA.id}`, 'o1')).status, [200, 204])
record('7.10', 'DELETE 他人草稿 O2', (await call('DELETE', `/events/${draftB.id}`, 'o2')).status, 403)
record('7.10', 'DELETE 草稿 participant', (await call('DELETE', `/events/${draftB.id}`, 'p')).status, 403)
record('7.10', 'DELETE 草稿 admin', (await call('DELETE', `/events/${draftB.id}`, 'admin')).status, [200, 204])

// 7.11 发布/取消/结束
record('7.11', 'publish 他人活动 O2->draftC', (await call('POST', `/events/${draftC.id}/publish`, 'o2')).status, 403)
record('7.11', 'publish draftC participant', (await call('POST', `/events/${draftC.id}/publish`, 'p')).status, 403)
record('7.11', 'publish draftC O1', (await call('POST', `/events/${draftC.id}/publish`, 'o1')).status, 200)
record('7.11', 'cancel 他人活动 O2->E1', (await call('POST', `/events/${e1.id}/cancel`, 'o2', { cancel_reason: 'x' })).status, 403)
record('7.11', 'cancel E1 participant', (await call('POST', `/events/${e1.id}/cancel`, 'p', { cancel_reason: 'x' })).status, 403)
record('7.11', 'cancel eCancel O1', (await call('POST', `/events/${eCancel.id}/cancel`, 'o1', { cancel_reason: 'qa cancel' })).status, 200)
record('7.11', 'finish 他人活动 O2->E1', (await call('POST', `/events/${e1.id}/finish`, 'o2')).status, 403)
record('7.11', 'finish E1 participant', (await call('POST', `/events/${e1.id}/finish`, 'p')).status, 403)
record('7.11', 'finish E1 O1（未结束，允许 409）', (await call('POST', `/events/${e1.id}/finish`, 'o1')).status, [200, 409])

// 7.13 统计 / 7.14 名单 / 7.16 导出
record('7.13', 'stats admin', (await call('GET', `/events/${e1.id}/stats`, 'admin')).status, 200)
record('7.13', 'stats O1 本人', (await call('GET', `/events/${e1.id}/stats`, 'o1')).status, 200)
record('7.13', 'stats O2 他人', (await call('GET', `/events/${e1.id}/stats`, 'o2')).status, 403)
record('7.13', 'stats participant', (await call('GET', `/events/${e1.id}/stats`, 'p')).status, 403)
record('7.14', 'registrations admin', (await call('GET', `/events/${e1.id}/registrations`, 'admin')).status, 200)
record('7.14', 'registrations O1 本人', (await call('GET', `/events/${e1.id}/registrations`, 'o1')).status, 200)
record('7.14', 'registrations O2 他人', (await call('GET', `/events/${e1.id}/registrations`, 'o2')).status, 403)
record('7.14', 'registrations participant', (await call('GET', `/events/${e1.id}/registrations`, 'p')).status, 403)
record('7.16', 'export admin', (await call('GET', `/events/${e1.id}/registrations/export?status=active`, 'admin')).status, 200)
record('7.16', 'export O1 本人', (await call('GET', `/events/${e1.id}/registrations/export?status=active`, 'o1')).status, 200)
record('7.16', 'export O2 他人', (await call('GET', `/events/${e1.id}/registrations/export?status=active`, 'o2')).status, 403)
record('7.16', 'export participant', (await call('GET', `/events/${e1.id}/registrations/export?status=active`, 'p')).status, 403)

// 7.17 报名（各角色）
const regP = await call('POST', `/events/${e1.id}/registrations`, 'p')
record('7.17', '报名 participant', regP.status, [200, 201])
const regO2 = await call('POST', `/events/${e1.id}/registrations`, 'o2')
record('7.17', '报名 organizer O2', regO2.status, [200, 201])
const regAdmin = await call('POST', `/events/${e1.id}/registrations`, 'admin')
record('7.17', '报名 admin', regAdmin.status, [200, 201])

// 7.15 签到（拒绝路径）
const regPid = regP.body?.data?.id
const regO2id = regO2.body?.data?.id
const regAdminId = regAdmin.body?.data?.id
record('7.15', '签到 O2 他人报名', (await call('PATCH', `/registrations/${regPid}/check-in`, 'o2')).status, 403)
record('7.15', '签到 participant', (await call('PATCH', `/registrations/${regPid}/check-in`, 'p')).status, 403)

// 7.18 取消报名（必须在签到前：checked_in 后取消会按业务规则 409）
record('7.18', '取消本人报名 participant', (await call('POST', `/registrations/${regPid}/cancel`, 'p')).status, 200)
record('7.18', '取消本人报名 O2', (await call('POST', `/registrations/${regO2id}/cancel`, 'o2')).status, 200)
record('7.18', '取消他人报名 O2->admin 报名', (await call('POST', `/registrations/${regAdminId}/cancel`, 'o2')).status, 403)
record('7.18', 'admin 代取消', (await call('POST', `/registrations/${regAdminId}/cancel`, 'admin')).status, 200)

// 取消后重新报名（复用原记录），再验证允许签到的路径
const regP2 = await call('POST', `/events/${e1.id}/registrations`, 'p')
const regO2b = await call('POST', `/events/${e1.id}/registrations`, 'o2')
record('7.15', '签到 O1 本人活动', (await call('PATCH', `/registrations/${regP2.body?.data?.id}/check-in`, 'o1')).status, 200)
record('7.15', '签到 admin', (await call('PATCH', `/registrations/${regO2b.body?.data?.id}/check-in`, 'admin')).status, 200)

// 7.12 转移组织者（最后做，会改变归属）
record('7.12', '转移组织者 O1 调用', (await call('PATCH', `/admin/events/${e2.id}/organizer`, 'o1', { organizer_id: o1.id })).status, 403)
record('7.12', '转移组织者 admin', (await call('PATCH', `/admin/events/${e2.id}/organizer`, 'admin', { organizer_id: o1.id })).status, 200)

// 7.19 我的报名
for (const key of ['admin', 'o1', 'o2', 'p']) {
  record('7.19', `GET /me/registrations ${key}`, (await call('GET', '/me/registrations', key)).status, 200)
}

// 7.20 审计
record('7.20', 'audit admin', (await call('GET', '/audit-logs', 'admin')).status, 200)
for (const key of ['o1', 'o2', 'p']) {
  record('7.20', `audit ${key}`, (await call('GET', '/audit-logs', key)).status, 403)
}

const summary = {
  generatedAt: new Date().toISOString(),
  suffix,
  total: results.length,
  passed: results.filter((r) => r.ok).length,
  failed: results.filter((r) => !r.ok),
}
fs.mkdirSync('qa-evidence', { recursive: true })
fs.writeFileSync('qa-evidence/permission-matrix.json', JSON.stringify({ summary, results }, null, 2))
console.log(`\n[permission] ${summary.passed}/${summary.total} passed, ${summary.failed.length} failed`)
await api.dispose()
if (summary.failed.length > 0) process.exit(1)
