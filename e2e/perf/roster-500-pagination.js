/**
 * 单场 500 人名单分页压测。
 *
 * 验收口径（docs/08 §3.2）：500 行名单分页正常；名单 P95 ≤ 300ms；
 * 名单 meta.total 与统计 active_count 一致（这也是 CSV 导出行数校验的前提）。
 *
 * 必填环境变量：
 *   EVENT_ID                专用压测活动（已发布、报名开放、容量 ≥ K6_EXPECTED_ROWS）
 *   K6_ADMIN_PASSWORD       管理员密码（建号、造数、校验名单）
 * 造数二选一：
 *   K6_SEED_ROSTER=1 + K6_ROSTER_PASSWORD   脚本自动创建 500 个账号并报名
 *   或活动已由其他方式准备好 500 条有效报名（脚本只校验，不再造数）
 *
 * 可选：
 *   BASE_URL（默认 http://localhost）、API_PREFIX（默认 /api/v1）
 *   K6_EXPECTED_ROWS（默认 500）、K6_PAGE_SIZE（默认 50）
 *   K6_VUS（默认 5）、K6_DURATION（默认 30s）、K6_P95_MS（默认 300）
 *   K6_ERROR_RATE（默认 0.01）、K6_ROSTER_USER_PREFIX（默认 k6roster）
 *
 * 运行：
 *   k6 run -e BASE_URL=https://localhost -e EVENT_ID=<uuid> \
 *     -e K6_ADMIN_PASSWORD=*** -e K6_SEED_ROSTER=1 -e K6_ROSTER_PASSWORD=*** \
 *     perf/roster-500-pagination.js
 *
 * 注意：造数会写入 500 个账号与报名，仅用于专用压测环境，不要对生产执行。
 */
import http from 'k6/http'
import { check, fail } from 'k6'
import { Counter, Trend } from 'k6/metrics'
import { summarize } from './lib/summary.js'

const BASE_URL = (__ENV.BASE_URL || 'http://localhost').replace(/\/+$/, '')
const API_PREFIX = (__ENV.API_PREFIX || '/api/v1').replace(/\/+$/, '')
const API = `${BASE_URL}${API_PREFIX}`

const EVENT_ID = __ENV.EVENT_ID || ''
const ADMIN_USER = __ENV.K6_ADMIN_USER || __ENV.E2E_ADMIN_USER || 'admin'
const ADMIN_PASSWORD = __ENV.K6_ADMIN_PASSWORD || __ENV.E2E_ADMIN_PASSWORD || ''

const SEED_ROSTER = __ENV.K6_SEED_ROSTER === '1'
const ROSTER_PREFIX = __ENV.K6_ROSTER_USER_PREFIX || 'k6roster'
const ROSTER_PASSWORD = __ENV.K6_ROSTER_PASSWORD || ''
const EXPECTED_ROWS = intEnv('K6_EXPECTED_ROWS', intEnv('K6_ROSTER_USER_COUNT', 500))
const PAGE_SIZE = intEnv('K6_PAGE_SIZE', 50)
const VUS = intEnv('K6_VUS', 5)
const DURATION = __ENV.K6_DURATION || '30s'
const P95_MS = intEnv('K6_P95_MS', 300)
const ERROR_RATE = floatEnv('K6_ERROR_RATE', 0.01)

const rosterPageDuration = new Trend('roster_page_duration', true)
const rosterRowsVerified = new Counter('roster_rows_verified')

export const options = {
  scenarios: {
    roster_pagination: {
      executor: 'constant-vus',
      vus: VUS,
      duration: DURATION,
      gracefulStop: '10s',
      tags: { scenario: 'roster_pagination' },
    },
  },
  thresholds: {
    http_req_failed: [`rate<${ERROR_RATE}`],
    'http_req_duration{name:roster_page}': [`p(95)<${P95_MS}`],
    roster_page_duration: [`p(95)<${P95_MS}`],
    checks: ['rate>0.99'],
    roster_rows_verified: ['count>0'],
  },
  setupTimeout: '20m',
  teardownTimeout: '2m',
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
  userAgent: 'k6-event-registration-roster/1.0',
}

function intEnv(name, fallback) {
  const raw = __ENV[name]
  if (!raw) return fallback
  const value = Number.parseInt(raw, 10)
  return Number.isFinite(value) ? value : fallback
}

function floatEnv(name, fallback) {
  const raw = __ENV[name]
  if (!raw) return fallback
  const value = Number.parseFloat(raw)
  return Number.isFinite(value) ? value : fallback
}

function authHeaders(token) {
  return { Authorization: `Bearer ${token}` }
}

function login(username, password, tag) {
  const response = http.post(
    `${API}/auth/login`,
    JSON.stringify({ username, password }),
    {
      headers: { 'Content-Type': 'application/json' },
      tags: { name: tag },
      responseCallback: http.expectedStatuses(200),
      timeout: '10s',
    },
  )
  if (response.status !== 200) {
    fail(`登录失败 ${username}: HTTP ${response.status} ${String(response.body).slice(0, 300)}`)
  }
  return response.json('data')
}

function getEvent(token) {
  const response = http.get(`${API}/events/${EVENT_ID}`, {
    headers: authHeaders(token),
    tags: { name: 'event_detail' },
    responseCallback: http.expectedStatuses(200),
    timeout: '10s',
  })
  if (response.status !== 200) {
    fail(`读取活动失败: HTTP ${response.status} ${String(response.body).slice(0, 300)}`)
  }
  return response.json('data')
}

function getStats(token) {
  const response = http.get(`${API}/events/${EVENT_ID}/stats`, {
    headers: authHeaders(token),
    tags: { name: 'stats' },
    responseCallback: http.expectedStatuses(200),
    timeout: '10s',
  })
  if (response.status !== 200) {
    fail(`读取活动统计失败: HTTP ${response.status} ${String(response.body).slice(0, 300)}`)
  }
  return response.json('data')
}

function listPage(token, page) {
  const url =
    `${API}/events/${EVENT_ID}/registrations?status=active` +
    `&page=${page}&page_size=${PAGE_SIZE}`
  const response = http.get(url, {
    headers: authHeaders(token),
    tags: { name: 'roster_page' },
    responseCallback: http.expectedStatuses(200),
    timeout: '15s',
  })
  if (response.status !== 200) {
    fail(`读取名单失败: HTTP ${response.status} ${String(response.body).slice(0, 300)}`)
  }
  return response.json()
}

function ensureUser(adminToken, username, password) {
  const response = http.post(
    `${API}/users`,
    JSON.stringify({
      username,
      display_name: `K6 名单 ${username}`,
      role: 'participant',
      password,
    }),
    {
      headers: {
        'Content-Type': 'application/json',
        ...authHeaders(adminToken),
      },
      tags: { name: 'provision_user' },
      responseCallback: http.expectedStatuses(201, 409),
      timeout: '10s',
    },
  )
  if (response.status !== 201 && response.status !== 409) {
    fail(`创建名单账号 ${username} 失败: HTTP ${response.status} ${String(response.body).slice(0, 300)}`)
  }
}

function seedRegistrations(adminToken, targetRows) {
  for (let index = 1; index <= targetRows; index += 1) {
    const username = `${ROSTER_PREFIX}_${index}`
    ensureUser(adminToken, username, ROSTER_PASSWORD)
    const pair = login(username, ROSTER_PASSWORD, 'setup_user_login')

    const response = http.post(
      `${API}/events/${EVENT_ID}/registrations`,
      null,
      {
        headers: authHeaders(pair.access_token),
        tags: { name: 'seed_register' },
        responseCallback: http.expectedStatuses(200, 201, 409),
        timeout: '15s',
      },
    )

    if (response.status === 409) {
      let code = ''
      try {
        const body = response.json()
        code = body && body.error ? body.error.code : ''
      } catch (error) {
        // 非 JSON 响应，下面统一报错。
      }
      if (code === 'REGISTRATION_FULL') {
        fail('活动名额已满：请扩容容量或减少 K6_EXPECTED_ROWS。')
      }
      if (code !== 'REGISTRATION_DUPLICATED') {
        fail(`账号 ${username} 报名失败: 409 ${code} ${String(response.body).slice(0, 200)}`)
      }
    } else if (response.status !== 200 && response.status !== 201) {
      fail(`账号 ${username} 报名失败: HTTP ${response.status} ${String(response.body).slice(0, 300)}`)
    }

    if (index % 50 === 0) {
      console.log(`[roster] 已处理 ${index}/${targetRows} 个账号`)
    }
  }
}

export function setup() {
  if (!EVENT_ID) fail('缺少 EVENT_ID（500 人名单专用活动）。')
  if (!ADMIN_PASSWORD) {
    fail('缺少 K6_ADMIN_PASSWORD（或 E2E_ADMIN_PASSWORD）；造数与名单校验都需要管理员。')
  }
  if (EXPECTED_ROWS < 1) fail('K6_EXPECTED_ROWS 必须 ≥ 1。')
  if (PAGE_SIZE < 1 || PAGE_SIZE > 200) fail('K6_PAGE_SIZE 必须在 1–200 之间（后端上限 200）。')

  const admin = login(ADMIN_USER, ADMIN_PASSWORD, 'setup_admin_login')
  const event = getEvent(admin.access_token)
  if (event.status !== 'published') {
    fail(`活动状态为 ${event.status}，压测要求 published 且报名开放。`)
  }

  let stats = getStats(admin.access_token)
  if (stats.capacity < EXPECTED_ROWS) {
    fail(`活动容量 ${stats.capacity} 小于 K6_EXPECTED_ROWS=${EXPECTED_ROWS}，请先扩容。`)
  }

  if (SEED_ROSTER && stats.active_count < EXPECTED_ROWS) {
    if (!ROSTER_PASSWORD) {
      fail('K6_SEED_ROSTER=1 时必须提供 K6_ROSTER_PASSWORD（≥ 8 位）。')
    }
    // 即使已有部分报名，也按固定用户名重放；已报名的账号会返回 409 DUPLICATED。
    seedRegistrations(admin.access_token, EXPECTED_ROWS)
    stats = getStats(admin.access_token)
  }

  if (stats.active_count < EXPECTED_ROWS) {
    fail(
      `活动有效报名 ${stats.active_count} 条，少于 K6_EXPECTED_ROWS=${EXPECTED_ROWS}。` +
        '请设置 K6_SEED_ROSTER=1 造数，或改用已备好数据的活动。',
    )
  }
  if (stats.active_count > stats.capacity) {
    fail(`数据异常：active_count=${stats.active_count} > capacity=${stats.capacity}。`)
  }

  const firstPage = listPage(admin.access_token, 1)
  if (!firstPage.meta || firstPage.meta.total !== stats.active_count) {
    fail(
      `名单 meta.total=${firstPage.meta && firstPage.meta.total} 与统计 active_count=${stats.active_count} 不一致，` +
        '后续 CSV 行数验收会失真，请先排查。',
    )
  }

  console.log(
    `[roster] event=${EVENT_ID} total=${firstPage.meta.total} ` +
      `pages=${firstPage.meta.total_pages} page_size=${PAGE_SIZE} vus=${VUS}`,
  )

  return {
    adminToken: admin.access_token,
    total: firstPage.meta.total,
    totalPages: firstPage.meta.total_pages,
    capacity: stats.capacity,
    pageSize: PAGE_SIZE,
  }
}

export default function (data) {
  const page = ((__VU - 1 + __ITER) % data.totalPages) + 1
  const url =
    `${API}/events/${EVENT_ID}/registrations?status=active` +
    `&page=${page}&page_size=${data.pageSize}`

  const response = http.get(url, {
    headers: authHeaders(data.adminToken),
    tags: { name: 'roster_page' },
    responseCallback: http.expectedStatuses(200),
    timeout: '15s',
  })

  let body = {}
  try {
    body = response.json()
  } catch (error) {
    body = {}
  }
  const rows = Array.isArray(body.data) ? body.data : []
  const meta = body.meta || {}

  rosterPageDuration.add(response.timings.duration)
  rosterRowsVerified.add(rows.length)

  const lastPageExpected =
    data.total - (data.totalPages - 1) * data.pageSize

  check(response, {
    '名单请求 HTTP 200': (res) => res.status === 200,
    'data 为数组': () => Array.isArray(body.data),
    '返回行数不超过 page_size': () => rows.length <= data.pageSize,
    'meta.total 与基线一致': () => meta.total === data.total,
    'meta.page 与请求一致': () => meta.page === page,
    '本页行数符合分页规则': () =>
      page < data.totalPages ? rows.length === data.pageSize : rows.length === lastPageExpected,
    '行字段完整': () =>
      rows.every(
        (row) =>
          row &&
          row.id &&
          row.user &&
          row.user.username &&
          row.user.display_name &&
          row.status &&
          row.registered_at,
      ),
  })
}

export function teardown(data) {
  const stats = getStats(data.adminToken)
  const firstPage = listPage(data.adminToken, 1)

  check(stats, {
    '有效报名不少于预期': (value) => value.active_count >= EXPECTED_ROWS,
    '不超卖：active_count <= capacity': (value) => value.active_count <= value.capacity,
    '名单 meta.total 等于统计 active_count': () =>
      firstPage.meta && firstPage.meta.total === stats.active_count,
  })

  console.log(
    `[roster] final capacity=${stats.capacity} active=${stats.active_count} ` +
      `list_total=${firstPage.meta && firstPage.meta.total}`,
  )
}

export function handleSummary(data) {
  return {
    stdout: summarize(data),
    'k6-roster-500-summary.json': JSON.stringify(data, null, 2),
  }
}
