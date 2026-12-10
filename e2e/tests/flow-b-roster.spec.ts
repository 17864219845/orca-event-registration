import { expect, test } from '@playwright/test'
import { ApiClient } from '../support/api'
import { loadAccounts } from '../support/accounts'
import {
  CSV_HEADER,
  eventWindow,
  firstActiveCategory,
  toApiDateTime,
  uniqueSuffix,
} from '../support/data'
import {
  downloadCsv,
  expectToast,
  newAccountContext,
  parseCsv,
} from '../support/ui'

/**
 * E2E-2 / 活动当天：
 * 组织者打开名单 → UI 签到 → 统计卡更新 → 导出 CSV（7 列、行数 = 名单 total、签到人正确）。
 */
test('E2E-2 组织者签到后统计更新且导出 CSV 行列正确', async ({ browser, request }) => {
  const accounts = loadAccounts()
  const organizerApi = new ApiClient(request, accounts.organizer.accessToken)
  const participantApi = new ApiClient(request, accounts.participant.accessToken)
  const participant2Api = new ApiClient(request, accounts.participant2.accessToken)

  // 通过 API 准备干净数据：1 场活动 + 2 条有效报名，避免 UI 造数放大失败面。
  const category = await firstActiveCategory(organizerApi)
  const { start, end, deadline } = eventWindow()
  const title = `E2E名单-${uniqueSuffix()}`
  const event = await organizerApi.createEvent({
    title,
    description: 'Playwright E2E-2 名单与签到',
    category_id: category.id,
    start_at: toApiDateTime(start),
    end_at: toApiDateTime(end),
    location: 'E2E 签到场地',
    capacity: 5,
    registration_deadline: toApiDateTime(deadline),
  })
  await organizerApi.publishEvent(event.id)
  await participantApi.registerForEvent(event.id)
  await participant2Api.registerForEvent(event.id)

  const context = await newAccountContext(browser, accounts.organizer)
  const page = await context.newPage()
  await page.goto(`/manage/events/${event.id}/registrations`)

  await expect(page.locator('[data-test="registration-table"]')).toBeVisible()
  const stats = page.locator('[data-test="registration-stats"]')
  const statCard = (label: string) =>
    stats
      .locator('.stat-card')
      .filter({ has: page.locator('.stat-card__label', { hasText: label }) })

  await expect(statCard('有效报名').locator('.stat-card__value')).toHaveText('2')
  await expect(statCard('已签到').locator('.stat-card__value')).toHaveText('0')
  await expect(statCard('签到率').locator('.stat-card__value')).toHaveText('0.0%')
  await expect(page.locator('.export-scope')).toContainText('共 2 条')

  // UI 勾选签到：只签 participant，另一条保持“已报名”。
  const table = page.locator('[data-test="registration-table"]')
  const checkedInRow = table
    .locator('.el-table__row')
    .filter({ hasText: accounts.participant.displayName })
  await expect(checkedInRow).toBeVisible()
  await checkedInRow.locator('[data-test="check-in-button"]').first().click()
  await expectToast(page, '签到成功')

  await expect(statCard('已签到').locator('.stat-card__value')).toHaveText('1')
  await expect(statCard('签到率').locator('.stat-card__value')).toHaveText('50.0%')
  await expect(checkedInRow).toContainText('已签到')

  // 导出行数必须等于同一筛选下名单 meta.total。
  const list = await organizerApi.listRegistrations(event.id, {
    status: 'active',
    page: 1,
    page_size: 1,
  })
  expect(list.meta.total).toBe(2)

  const { filename, content } = await downloadCsv(page, async () => {
    await page.locator('[data-test="export-button"]').click()
  })

  // D-QA-02：文件名需含活动标题、当前筛选状态与日期。
  expect(filename).toMatch(
    new RegExp(`^event-${event.id.slice(0, 8)}-${title}-active-\\d{8}\\.csv$`),
  )
  console.log(`[e2e] E2E-2 导出文件名：${filename}`)
  expect(content.charCodeAt(0)).toBe(0xfeff)

  const rows = parseCsv(content.replace(/^﻿/, ''))
  expect(rows[0]).toEqual([...CSV_HEADER])
  expect(rows).toHaveLength(list.meta.total + 1)
  for (const row of rows) expect(row).toHaveLength(7)

  const byUsername = new Map(rows.slice(1).map((row) => [row[1], row]))
  const checkedIn = byUsername.get(accounts.participant.username)
  const pending = byUsername.get(accounts.participant2.username)

  expect(checkedIn, 'CSV 应包含已签到参与者').toBeDefined()
  expect(checkedIn?.[2]).toBe(accounts.participant.displayName)
  expect(checkedIn?.[3]).toBe('已签到')
  expect(checkedIn?.[4]).not.toBe('')
  expect(checkedIn?.[5]).not.toBe('')
  expect(checkedIn?.[6]).toBe(accounts.organizer.displayName)

  expect(pending, 'CSV 应包含未签到参与者').toBeDefined()
  expect(pending?.[3]).toBe('已报名')
  expect(pending?.[5]).toBe('')
  expect(pending?.[6]).toBe('')

  await context.close()
})
