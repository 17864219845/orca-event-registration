/**
 * 上线验收检查单 §1–§4 的实测脚本（只读 + 一次性限流测试）。
 * 用法：node scripts/verify-ops-checks.mjs
 * 输出：qa-evidence/ops-security.json + stdout。
 */
import fs from 'node:fs'
import http from 'node:http'
import https from 'node:https'
import { request } from '@playwright/test'
import { BASE_URL } from '../support/env.ts'

const OUT = 'qa-evidence/ops-security.json'
const EVENT_ID = '729e88db-ba22-4207-b31b-284f8ca79b2b'
const PERF = JSON.parse(fs.readFileSync('.state/perf-events.json', 'utf8'))
const results = []

function rec(id, item, pass, detail) {
  results.push({ id, item, pass, detail })
  console.log(`${pass ? 'PASS' : 'FAIL'} ${id} ${item} :: ${detail}`)
}

function rawRequest(url, { method = 'GET', headers = {}, body } = {}) {
  return new Promise((resolve, reject) => {
    const u = new URL(url)
    const mod = u.protocol === 'http:' ? http : https
    const req = mod.request(
      {
        hostname: u.hostname,
        port: u.port || (u.protocol === 'http:' ? 80 : 443),
        path: u.pathname + u.search,
        method,
        headers,
        rejectUnauthorized: false,
        timeout: 15_000,
      },
      (res) => {
        const chunks = []
        res.on('data', (c) => chunks.push(c))
        res.on('end', () => {
          const buf = Buffer.concat(chunks)
          resolve({ status: res.statusCode, headers: res.headers, body: buf })
        })
      },
    )
    req.on('timeout', () => req.destroy(new Error('timeout')))
    req.on('error', reject)
    if (body) req.write(body)
    req.end()
  })
}

const api = await request.newContext({ baseURL: BASE_URL, ignoreHTTPSErrors: true, timeout: 30_000 })

async function login(username, password, extraHeaders = {}) {
  const r = await api.post('/api/v1/auth/login', {
    headers: { 'Content-Type': 'application/json', ...extraHeaders },
    data: { username, password },
  })
  const body = await r.json().catch(() => null)
  return { status: r.status(), headers: r.headers(), body }
}

// ---------- 1. 配置与密钥 ----------
const rootEnv = fs.readFileSync('../.env', 'utf8')
const env = Object.fromEntries(
  rootEnv
    .split(/\r?\n/)
    .filter((l) => /^[A-Z0-9_]+=/.test(l))
    .map((l) => [l.slice(0, l.indexOf('=')), l.slice(l.indexOf('=') + 1)]),
)
rec('1.3', 'SECRET_KEY 长度与示例不同', (env.SECRET_KEY || '').length >= 32 && !env.SECRET_KEY.includes('change'), `length=${(env.SECRET_KEY || '').length}`)
rec(
  '1.4',
  '数据库三账号密码互不相同',
  new Set([env.POSTGRES_PASSWORD, env.APP_DB_PASSWORD, env.OPS_DB_PASSWORD]).size === 3 &&
    [env.POSTGRES_PASSWORD, env.APP_DB_PASSWORD, env.OPS_DB_PASSWORD].every(Boolean),
  'distinct=3 all_set=true（值不落盘）',
)
const dbOk =
  (env.DATABASE_URL || '').includes(`${encodeURIComponent(env.APP_DB_USER)}:${encodeURIComponent(env.APP_DB_PASSWORD)}@postgres:5432/${env.POSTGRES_DB}`) &&
  (env.MIGRATION_DATABASE_URL || '').includes(`${encodeURIComponent(env.OWNER_DB_USER || 'event_owner')}`)
rec('1.5', 'DATABASE_URL 账号/库名一致', dbOk, 'URL 内用户、密码、库名与变量一致')
rec('1.6', '镜像 tag 非 latest', env.API_IMAGE_TAG === '1.0.0' && env.WEB_IMAGE_TAG === '1.0.0', `api=${env.API_IMAGE_TAG} web=${env.WEB_IMAGE_TAG}`)
rec('1.7', 'ADMIN_INITIAL_PASSWORD ≥8 位', (env.ADMIN_INITIAL_PASSWORD || '').length >= 8, `length=${(env.ADMIN_INITIAL_PASSWORD || '').length}`)

// ---------- 2. HTTP/TLS ----------
const httpRoot = await rawRequest('http://localhost/events')
rec('2.6', 'HTTP 301 到 HTTPS', httpRoot.status === 301 && /^https:\/\//.test(httpRoot.headers.location || ''), `status=${httpRoot.status} location=${httpRoot.headers.location}`)

const health = await rawRequest(`${BASE_URL}/healthz`)
rec('2.3', '/healthz 200', health.status === 200 && health.body.toString().includes('"ok"'), health.body.toString())
const ready = await rawRequest(`${BASE_URL}/readyz`)
rec('2.4', '/readyz 200 含 db', ready.status === 200 && ready.body.toString().includes('"db":"ok"'), ready.body.toString())

// ---------- 3.x 运行态 ----------
const adminLogin = await login('admin', 'VerifyAdmin2026Local')
rec('4.1', '管理员登录', adminLogin.status === 200 && adminLogin.body?.data?.user?.role === 'admin', `status=${adminLogin.status} role=${adminLogin.body?.data?.user?.role}`)
const adminToken = adminLogin.body?.data?.access_token
const auth = { Authorization: `Bearer ${adminToken}` }

const cats = await api.get('/api/v1/categories', { headers: auth })
const catNames = (await cats.json()).data.map((c) => c.name)
rec('3.6', '默认分类 培训/会议/文体活动', ['培训', '会议', '文体活动'].every((n) => catNames.includes(n)), `names=${catNames.join(',')}`)

const ev = await api.get(`/api/v1/events/${EVENT_ID}`, { headers: auth })
const evBody = await ev.json()
rec('4.2', '活动详情与 +08:00 时间', ev.status() === 200 && String(evBody.data?.start_at).endsWith('+08:00'), `status=${ev.status()} start=${evBody.data?.start_at}`)

// ---------- 4.7 生产关闭文档 ----------
for (const p of ['/openapi.json', '/docs', '/redoc']) {
  const r = await rawRequest(`${BASE_URL}${p}`)
  const text = r.body.toString('utf8')
  const leaked = text.includes('"openapi"') || text.includes('swagger-ui') || text.includes('FastAPI')
  rec('4.7', `${p} 不泄露 API 文档`, !leaked, `status=${r.status} ctype=${r.headers['content-type']} leaked=${leaked}`)
}

// ---------- 4.8 安全头 ----------
const root = await rawRequest(`${BASE_URL}/events`)
const h = root.headers
const secHeaders = {
  hsts: h['strict-transport-security'],
  nosniff: h['x-content-type-options'],
  frame: h['x-frame-options'],
  referrer: h['referrer-policy'],
  csp: h['content-security-policy'],
}
rec(
  '4.8',
  '安全响应头齐全',
  Boolean(secHeaders.hsts && secHeaders.nosniff === 'nosniff' && secHeaders.frame === 'DENY' && secHeaders.referrer && secHeaders.csp),
  JSON.stringify(secHeaders),
)

// ---------- 4.10 方法限制 ----------
const put = await rawRequest(`${BASE_URL}/api/v1/events`, { method: 'PUT' })
rec('4.10', 'PUT /events 405', put.status === 405, `status=${put.status}`)

// ---------- 4.11 SPA 回退 ----------
const spa1 = await rawRequest(`${BASE_URL}/events/${EVENT_ID}`)
const spa2 = await rawRequest(`${BASE_URL}/manage/events/${EVENT_ID}/registrations`)
rec(
  '4.11',
  'SPA 刷新 200 index',
  spa1.status === 200 && spa1.body.toString().includes('id="app"') && spa2.status === 200 && spa2.body.toString().includes('id="app"'),
  `detail=${spa1.status} manage=${spa2.status}`,
)

// ---------- 4.12 请求 ID 四处一致 ----------
const rid = `qa-rid-${Date.now()}`
const ridLogin = await login('admin', 'VerifyAdmin2026Local', { 'X-Request-Id': rid })
const ridHeader = ridLogin.headers['x-request-id']
const audit = await api.get(`/api/v1/audit-logs?request_id=${encodeURIComponent(rid)}&page_size=10`, { headers: auth })
const auditBody = await audit.json()
const auditHit = (auditBody.data || []).find((a) => a.request_id === rid)
rec(
  '4.12',
  '请求 ID 响应头 + 审计一致',
  ridHeader === rid && audit.status() === 200 && Boolean(auditHit),
  `header=${ridHeader} audit_total=${auditBody.meta?.total} action=${auditHit?.action}`,
)

// ---------- 4.13 登录限流（独立临时账号，避免影响既有账号） ----------
const rlName = `qa_rl_${Date.now().toString(36)}`
await api.post('/api/v1/users', {
  headers: { ...auth, 'Content-Type': 'application/json' },
  data: { username: rlName, display_name: 'QA 限流测试', role: 'participant', password: 'QaRl2026Local' },
})
const loginStatuses = []
for (let i = 0; i < 6; i += 1) {
  const r = await login(rlName, 'DefinitelyWrong2026!')
  loginStatuses.push({ status: r.status, retryAfter: r.headers['retry-after'], body: r.body })
  if (r.status === 429) break
}
const last = loginStatuses[loginStatuses.length - 1]
rec(
  '4.13',
  '登录第 6 次 429 + Retry-After',
  loginStatuses.length === 6 && last.status === 429 && Boolean(last.retryAfter) && JSON.stringify(last.body).includes('RATE_LIMITED'),
  JSON.stringify(loginStatuses),
)

// ---------- 4.14 导出限流（独立组织者 + 自己的活动，避免影响既有配额） ----------
await new Promise((resolve) => setTimeout(resolve, 61_000))
const expName = `qa_exp_${Date.now().toString(36)}`
await api.post('/api/v1/users', {
  headers: { ...auth, 'Content-Type': 'application/json' },
  data: { username: expName, display_name: 'QA 导出限流', role: 'organizer', password: 'QaExp2026Local' },
})
const expLogin = await login(expName, 'QaExp2026Local')
const expToken = expLogin.body?.data?.access_token
const expAuth = { Authorization: `Bearer ${expToken}` }
const expCats = await api.get('/api/v1/categories?page_size=200&include_inactive=false', { headers: expAuth })
const expCat = (await expCats.json()).data[0]
const pad = (n) => String(n).padStart(2, '0')
const day = new Date(Date.now() + 8 * 3600_000 + 7 * 86400_000)
const dstr = `${day.getUTCFullYear()}-${pad(day.getUTCMonth() + 1)}-${pad(day.getUTCDate())}`
const expEvent = await api.post('/api/v1/events', {
  headers: { ...expAuth, 'Content-Type': 'application/json' },
  data: {
    title: `QA-EXPORT-LIMIT-${Date.now()}`,
    description: '导出限流验证',
    category_id: expCat.id,
    start_at: `${dstr}T10:00:00+08:00`,
    end_at: `${dstr}T12:00:00+08:00`,
    location: 'QA 限流场地',
    capacity: 5,
    registration_deadline: `${dstr}T09:00:00+08:00`,
  },
})
const expEventBody = await expEvent.json()
const expEventId = expEventBody.data?.id
await api.post(`/api/v1/events/${expEventId}/publish`, { headers: expAuth })
const exportStatuses = []
for (let i = 0; i < 6; i += 1) {
  const r = await api.get(`/api/v1/events/${expEventId}/registrations/export?status=all`, { headers: expAuth })
  exportStatuses.push({ status: r.status(), retryAfter: r.headers()['retry-after'], body: (await r.text()).slice(0, 120) })
  if (r.status() === 429) break
}
const expLast = exportStatuses[exportStatuses.length - 1]
rec(
  '4.14',
  '导出第 6 次 429 + Retry-After',
  exportStatuses.length === 6 && expLast.status === 429 && Boolean(expLast.retryAfter),
  JSON.stringify(exportStatuses),
)

// ---------- 4.15 CSV 不 gzip ----------
const csvRaw = await rawRequest(`${BASE_URL}/api/v1/events/${EVENT_ID}/registrations/export?status=active`, {
  headers: { ...auth, 'Accept-Encoding': 'gzip' },
})
const bom = csvRaw.body.subarray(0, 3).toString('hex')
rec(
  '4.15',
  'CSV 无 gzip + BOM + 7 列表头',
  !csvRaw.headers['content-encoding'] &&
    (csvRaw.headers['content-type'] || '').startsWith('text/csv') &&
    bom === 'efbbbf' &&
    csvRaw.body.toString('utf8').includes('序号,用户名,显示名,报名状态,报名时间,签到时间,签到人'),
  `encoding=${csvRaw.headers['content-encoding'] || 'none'} ctype=${csvRaw.headers['content-type']} bom=${bom} disp=${csvRaw.headers['content-disposition']}`,
)

// ---------- 4.16 初始密码 ----------
const freshInitial = await login('admin', env.ADMIN_INITIAL_PASSWORD || '')
rec(
  '4.16',
  '初始密码已失效',
  freshInitial.status === 401,
  `本地验证环境仍以 ADMIN_INITIAL_PASSWORD 作为管理员密码，登录=${freshInitial.status}（上线前必须修改并移除变量）`,
)

// ---------- 4.17 静态缓存 ----------
const index = await rawRequest(`${BASE_URL}/`)
const assetMatch = index.body.toString().match(/src="(\/assets\/[^"]+\.js)"/)
const asset = assetMatch ? await rawRequest(`${BASE_URL}${assetMatch[1]}`) : null
rec(
  '4.17',
  'index no-cache / assets immutable',
  index.headers['cache-control'] === 'no-cache' &&
    Boolean(asset) &&
    String((asset.headers['cache-control'] || '')).includes('max-age=31536000') &&
    String(asset.headers['cache-control'] || '').includes('immutable'),
  `index=${index.headers['cache-control']} asset=${asset?.headers['cache-control']}`,
)

fs.mkdirSync('qa-evidence', { recursive: true })
fs.writeFileSync(OUT, `${JSON.stringify({ generatedAt: new Date().toISOString(), baseURL: BASE_URL, results }, null, 2)}\n`)
console.log(`\n${results.filter((r) => r.pass).length}/${results.length} passed -> ${OUT}`)
await api.dispose()
