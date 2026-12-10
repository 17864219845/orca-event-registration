/**
 * 为 k6 500 人名单压测批量造数：创建 500 个参与者、报名、全部签到。
 * 用法：node scripts/seed-roster-500.mjs <EVENT_ID> [COUNT] [CONCURRENCY]
 * 要求 EVENT_ID 为已发布、容量 >= COUNT 的活动；失败非零退出。
 */
import fs from 'node:fs'
import { request } from '@playwright/test'
import { BASE_URL, ACCOUNTS_FILE } from '../support/env.ts'

const EVENT_ID = process.argv[2]
const COUNT = Number.parseInt(process.argv[3] || '500', 10)
const CONCURRENCY = Number.parseInt(process.argv[4] || '20', 10)
const PASSWORD = 'PerfPass2026Local'
if (!EVENT_ID) {
  console.error('用法: node scripts/seed-roster-500.mjs <EVENT_ID> [COUNT] [CONCURRENCY]')
  process.exit(2)
}

const accounts = JSON.parse(fs.readFileSync(ACCOUNTS_FILE, 'utf8'))
const adminToken = accounts.admin.accessToken
const api = await request.newContext({ baseURL: BASE_URL, ignoreHTTPSErrors: true, timeout: 60_000 })
const auth = { Authorization: `Bearer ${adminToken}` }
const jsonHeaders = { ...auth, 'Content-Type': 'application/json' }

let done = 0
const errors = []

async function one(index, attempt = 0) {
  const username = `k6roster_${index}`
  try {
    let userResp = await api.post('/api/v1/users', {
      headers: jsonHeaders,
      data: { username, display_name: `K6 名单 ${username}`, role: 'participant', password: PASSWORD },
    })
    let user
    if (userResp.status() === 201) {
      user = (await userResp.json()).data
    } else if (userResp.status() === 409) {
      const found = await api.get(`/api/v1/users?q=${encodeURIComponent(username)}&page_size=50`, { headers: auth })
      user = (await found.json()).data.find((u) => u.username === username)
      if (!user) throw new Error('409 but user not found')
    } else {
      throw new Error(`create user ${userResp.status()} ${(await userResp.text()).slice(0, 200)}`)
    }

    const login = await api.post('/api/v1/auth/login', {
      headers: { 'Content-Type': 'application/json' },
      data: { username, password: PASSWORD },
    })
    if (!login.ok()) throw new Error(`login ${login.status()} ${(await login.text()).slice(0, 200)}`)
    const token = (await login.json()).data.access_token

    let regResp = await api.post(`/api/v1/events/${EVENT_ID}/registrations`, {
      headers: { Authorization: `Bearer ${token}` },
    })
    let reg
    if (regResp.status() === 201 || regResp.status() === 200) {
      reg = (await regResp.json()).data
    } else if (regResp.status() === 409) {
      const body = await regResp.json()
      if (body?.error?.code !== 'REGISTRATION_DUPLICATED') {
        throw new Error(`register ${regResp.status()} ${JSON.stringify(body).slice(0, 200)}`)
      }
      const list = await api.get(`/api/v1/events/${EVENT_ID}/registrations?status=all&q=${encodeURIComponent(username)}&page_size=5`, { headers: auth })
      reg = (await list.json()).data.find((r) => r.user.username === username)
      if (!reg) throw new Error('duplicated but registration not found')
    } else {
      throw new Error(`register ${regResp.status()} ${(await regResp.text()).slice(0, 200)}`)
    }

    if (reg.status !== 'checked_in') {
      const ci = await api.patch(`/api/v1/registrations/${reg.id}/check-in`, { headers: auth })
      if (!ci.ok()) throw new Error(`check-in ${ci.status()} ${(await ci.text()).slice(0, 200)}`)
    }
  } catch (error) {
    if (attempt < 2) return one(index, attempt + 1)
    errors.push(`${username}: ${error instanceof Error ? error.message : String(error)}`)
  } finally {
    done += 1
    if (done % 50 === 0) console.log(`[seed] ${done}/${COUNT}`)
  }
}

let cursor = 1
async function worker() {
  while (true) {
    const index = cursor++
    if (index > COUNT) return
    await one(index)
  }
}
await Promise.all(Array.from({ length: CONCURRENCY }, () => worker()))

const statsResp = await api.get(`/api/v1/events/${EVENT_ID}/stats`, { headers: auth })
const stats = (await statsResp.json()).data
console.log('[seed] stats', JSON.stringify(stats))
console.log(`[seed] errors=${errors.length}`)
for (const e of errors.slice(0, 20)) console.log('  -', e)
await api.dispose()
if (errors.length > 0 || stats.active_count < COUNT) process.exit(1)
