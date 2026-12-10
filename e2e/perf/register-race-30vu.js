/**
 * 30 并发抢最后 N 个名额（默认 N=1）。
 *
 * 验收口径（docs/08 §3.2）：成功数 = 开跑前剩余名额，其余为 409 REGISTRATION_FULL，
 * 有效报名不超过容量，报名 P95 ≤ 300ms，且不出现 5xx。
 *
 * 必填环境变量：
 *   EVENT_ID                已发布、报名开放、容量与剩余名额符合预期的活动
 *   K6_ADMIN_PASSWORD       管理员密码（用于预检/终检与自动建号）
 * 二选一：
 *   K6_USERS="u1:pass1,u2:pass2,..."   至少 K6_VUS 个不同账号
 *   或 K6_USER_PASSWORD + K6_USER_PREFIX/K6_USER_COUNT（脚本自动建号）
 *
 * 可选：
 *   BASE_URL（默认 http://localhost）、API_PREFIX（默认 /api/v1）
 *   K6_VUS（默认 30）、K6_EXPECTED_REMAINING（默认 1）、K6_P95_MS（默认 300）
 *   K6_ERROR_RATE（默认 0.01）、K6_ADMIN_USER（默认 admin）
 *
 * 运行：
 *   k6 run -e BASE_URL=https://localhost -e EVENT_ID=<uuid> \
 *     -e K6_ADMIN_PASSWORD=*** -e K6_USER_PASSWORD=*** \
 *     perf/register-race-30vu.js
 *
 * 注意：该脚本会产生真实报名数据；请使用专用压测活动，不要对生产活动执行。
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
const USERS_ENV = __ENV.K6_USERS || ''
const USER_PREFIX = __ENV.K6_USER_PREFIX || 'k6race'
const USER_PASSWORD = __ENV.K6_USER_PASSWORD || ''

const VUS = intEnv('K6_VUS', 30)
const USER_COUNT = intEnv('K6_USER_COUNT', VUS)
const EXPECTED_REMAINING = intEnv('K6_EXPECTED_REMAINING', 1)
const P95_MS = intEnv('K6_P95_MS', 300)
const ERROR_RATE = floatEnv('K6_ERROR_RATE', 0.01)
const MAX_DURATION = __ENV.K6_MAX_DURATION || '60s'
const EXPECTED_FULL = Math.max(VUS - EXPECTED_REMAINING, 0)

const registrationSuccess = new Counter('registration_success')
const registrationFull = new Counter('registration_full')
const registrationUnexpected = new Counter('registration_unexpected')
const registrationDuration = new Trend('registration_duration', true)

export const options = {
  scenarios: {
    register_race: {
      executor: 'shared-iterations',
      vus: VUS,
      iterations: VUS,
      maxDuration: MAX_DURATION,
      tags: { scenario: 'register_race' },
    },
  },
  thresholds: {
    http_req_failed: [`rate<${ERROR_RATE}`],
    'http_req_duration{name:register}': [`p(95)<${P95_MS}`],
    registration_duration: [`p(95)<${P95_MS}`],
    checks: ['rate>0.99'],
    registration_unexpected: ['count==0'],
    registration_success: [`count==${EXPECTED_REMAINING}`],
    registration_full: [`count==${EXPECTED_FULL}`],
  },
  setupTimeout: '5m',
  teardownTimeout: '2m',
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
  userAgent: 'k6-event-registration-race/1.0',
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

function ensureUser(adminToken, username, password) {
  const response = http.post(
    `${API}/users`,
    JSON.stringify({
      username,
      display_name: `K6 压测 ${username}`,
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
    fail(`创建压测账号 ${username} 失败: HTTP ${response.status} ${String(response.body).slice(0, 300)}`)
  }
}

function parseUsers(raw) {
  return raw
    .split(/[\n,]+/)
    .map((item) => item.trim())
    .filter(Boolean)
    .map((entry) => {
      const separator = entry.indexOf(':')
      if (separator <= 0 || separator === entry.length - 1) {
        fail(`K6_USERS 条目格式错误（应为 username:password）：${entry}`)
      }
      return {
        username: entry.slice(0, separator),
        password: entry.slice(separator + 1),
      }
    })
}

export function setup() {
  if (!EVENT_ID) {
    fail(
      '缺少 EVENT_ID。请先把压测活动准备为“已发布、报名开放、仅剩 K6_EXPECTED_REMAINING 个名额”。',
    )
  }
  if (!ADMIN_PASSWORD) {
    fail('缺少 K6_ADMIN_PASSWORD（或 E2E_ADMIN_PASSWORD）；预检、终检与自动建号都需要管理员。')
  }
  if (EXPECTED_REMAINING < 1) fail('K6_EXPECTED_REMAINING 必须 ≥ 1。')
  if (EXPECTED_REMAINING > VUS) fail('K6_EXPECTED_REMAINING 不能大于 K6_VUS。')

  const admin = login(ADMIN_USER, ADMIN_PASSWORD, 'setup_admin_login')
  const stats = getStats(admin.access_token)

  if (stats.remaining !== EXPECTED_REMAINING) {
    fail(
      `活动剩余名额为 ${stats.remaining}（capacity=${stats.capacity}, active=${stats.active_count}），` +
        `与 K6_EXPECTED_REMAINING=${EXPECTED_REMAINING} 不一致。` +
        '请使用专用活动并重新准备名额，避免压测结论失真。',
    )
  }

  let users = parseUsers(USERS_ENV)
  if (users.length === 0) {
    if (!USER_PASSWORD) {
      fail('缺少 K6_USER_PASSWORD（自动建号时必填），或通过 K6_USERS 提供账号。')
    }
    users = []
    for (let index = 1; index <= USER_COUNT; index += 1) {
      const username = `${USER_PREFIX}_${index}`
      ensureUser(admin.access_token, username, USER_PASSWORD)
      users.push({ username, password: USER_PASSWORD })
    }
  }

  if (users.length < VUS) {
    fail(`可用账号数 ${users.length} 少于 K6_VUS=${VUS}；每个并发必须使用不同账号。`)
  }

  const tokens = users.slice(0, VUS).map((user) => {
    const pair = login(user.username, user.password, 'setup_user_login')
    return { username: user.username, access_token: pair.access_token }
  })

  console.log(
    `[race] event=${EVENT_ID} capacity=${stats.capacity} active=${stats.active_count} ` +
      `remaining=${stats.remaining} vus=${VUS}`,
  )

  return {
    tokens,
    adminToken: admin.access_token,
    remaining: stats.remaining,
    capacity: stats.capacity,
    activeBefore: stats.active_count,
  }
}

export default function (data) {
  const token = data.tokens[(__VU - 1) % data.tokens.length].access_token
  const response = http.post(`${API}/events/${EVENT_ID}/registrations`, null, {
    headers: authHeaders(token),
    tags: { name: 'register' },
    responseCallback: http.expectedStatuses(200, 201, 409),
    timeout: '15s',
  })

  let errorCode = ''
  try {
    const body = response.json()
    if (body && body.error) errorCode = body.error.code || ''
  } catch (error) {
    // 成功响应无需解析错误码。
  }

  const success = response.status === 201 || response.status === 200
  const full = response.status === 409 && errorCode === 'REGISTRATION_FULL'
  if (success) {
    registrationSuccess.add(1)
  } else if (full) {
    registrationFull.add(1)
  } else {
    registrationUnexpected.add(1)
  }
  registrationDuration.add(response.timings.duration)

  check(response, {
    'register: 成功或 409 REGISTRATION_FULL': () => success || full,
    'register: 无 5xx': (res) => res.status < 500,
  })
}

export function teardown(data) {
  const stats = getStats(data.adminToken)
  check(stats, {
    '不超卖：active_count <= capacity': (value) => value.active_count <= value.capacity,
    '成功数等于开跑前剩余名额': (value) =>
      value.active_count === data.activeBefore + data.remaining,
    '剩余名额已耗尽': (value) => value.remaining === 0,
  })

  console.log(
    `[race] final capacity=${stats.capacity} active=${stats.active_count} ` +
      `checked_in=${stats.checked_in_count} remaining=${stats.remaining}`,
  )
}

export function handleSummary(data) {
  return {
    stdout: summarize(data),
    'k6-register-race-summary.json': JSON.stringify(data, null, 2),
  }
}
