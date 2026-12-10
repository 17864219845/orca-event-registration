/**
 * 创建 k6 专用活动（每次运行唯一标题）。
 * 用法：node scripts/prepare-perf-events.mjs
 * 输出：.state/perf-events.json，并在 stdout 打印事件 ID 与容量。
 */
import fs from 'node:fs'
import path from 'node:path'
import { request } from '@playwright/test'
import { BASE_URL, ACCOUNTS_FILE } from '../support/env.ts'

const accounts = JSON.parse(fs.readFileSync(ACCOUNTS_FILE, 'utf8'))
const adminToken = accounts.admin.accessToken
const api = await request.newContext({ baseURL: BASE_URL, ignoreHTTPSErrors: true })
const headers = { Authorization: `Bearer ${adminToken}` }

const catResp = await api.get('/api/v1/categories?page_size=200&include_inactive=false', { headers })
if (!catResp.ok()) throw new Error(`categories ${catResp.status()} ${await catResp.text()}`)
const cat = (await catResp.json()).data.find((c) => c.is_active)
if (!cat) throw new Error('没有可用分类')

const now = new Date()
const pad = (n) => String(n).padStart(2, '0')
function shanghai(offsetDays, hour) {
  const t = new Date(now.getTime() + 8 * 3600_000 + offsetDays * 86400_000)
  return `${t.getUTCFullYear()}-${pad(t.getUTCMonth() + 1)}-${pad(t.getUTCDate())}T${pad(hour)}:00:00+08:00`
}
const suffix = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`

async function createPublished(title, capacity) {
  const payload = {
    title,
    description: `k6 压测专用活动 ${suffix}`,
    category_id: cat.id,
    start_at: shanghai(5, 10),
    end_at: shanghai(5, 12),
    location: 'k6 压测场地',
    capacity,
    registration_deadline: shanghai(4, 10),
  }
  const created = await api.post('/api/v1/events', { headers: { ...headers, 'Content-Type': 'application/json' }, data: payload })
  if (!created.ok()) throw new Error(`create event ${created.status()} ${await created.text()}`)
  const event = (await created.json()).data
  const pub = await api.post(`/api/v1/events/${event.id}/publish`, { headers })
  if (!pub.ok()) throw new Error(`publish ${pub.status()} ${await pub.text()}`)
  return event
}

const race = await createPublished(`PERF-RACE-${suffix}`, 1)
const roster = await createPublished(`PERF-ROSTER-${suffix}`, 500)

const out = {
  createdAt: new Date().toISOString(),
  suffix,
  race: { id: race.id, title: race.title, capacity: race.capacity },
  roster: { id: roster.id, title: roster.title, capacity: roster.capacity },
}
fs.mkdirSync(path.dirname(ACCOUNTS_FILE), { recursive: true })
fs.writeFileSync(path.join(path.dirname(ACCOUNTS_FILE), 'perf-events.json'), JSON.stringify(out, null, 2))
console.log(JSON.stringify(out, null, 2))
await api.dispose()
