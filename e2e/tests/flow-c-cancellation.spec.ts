import { expect, test } from '@playwright/test'
import { ApiClient } from '../support/api'
import { loadAccounts } from '../support/accounts'
import {
  eventWindow,
  firstActiveCategory,
  toApiDateTime,
  uniqueSuffix,
} from '../support/data'
import { newAccountContext } from '../support/ui'

/**
 * E2E-3（验收任务口径）：
 * 活动取消后参与者列表不可见、本人仍可在“我的报名/详情”看到取消状态与原因；
 * 参与者访问管理页被 403 拦截；管理员操作日志可按资源 ID 查到取消记录。
 *
 * 同时覆盖 docs/08 §3.1 E2E-3 的核心断言：取消后重报复用同一条记录（ID 不变）。
 */
test('E2E-3 活动取消的可见性、权限与审计记录', async ({ browser, request }) => {
  const accounts = loadAccounts()
  const organizerApi = new ApiClient(request, accounts.organizer.accessToken)
  const participantApi = new ApiClient(request, accounts.participant.accessToken)

  const category = await firstActiveCategory(organizerApi)
  const { start, end, deadline } = eventWindow()
  const suffix = uniqueSuffix()
  const title = `E2E取消-${suffix}`
  const cancelReason = `E2E 取消原因 ${suffix}`

  const event = await organizerApi.createEvent({
    title,
    description: 'Playwright E2E-3 取消可见性与审计',
    category_id: category.id,
    start_at: toApiDateTime(start),
    end_at: toApiDateTime(end),
    location: 'E2E 取消场地',
    capacity: 5,
    registration_deadline: toApiDateTime(deadline),
  })
  await organizerApi.publishEvent(event.id)

  // 取消 → 重报，验证复用原记录（docs/08 E2E-3）。
  const firstRegistration = await participantApi.registerForEvent(event.id)
  const cancelledRegistration = await participantApi.cancelRegistration(firstRegistration.id)
  expect(cancelledRegistration.status).toBe('cancelled')
  const secondRegistration = await participantApi.registerForEvent(event.id)
  expect(secondRegistration.id).toBe(firstRegistration.id)

  // 组织者取消活动。
  const cancelledEvent = await organizerApi.cancelEvent(event.id, cancelReason)
  expect(cancelledEvent.status).toBe('cancelled')

  // 参与者仍可读取自己报过名的已取消活动详情。
  const detail = await participantApi.getEvent(event.id)
  expect(detail.status).toBe('cancelled')
  expect(detail.cancel_reason).toBe(cancelReason)

  // 公共活动列表不应再返回该活动。
  const publicListResponse = await participantApi.raw(
    'GET',
    `/events?q=${encodeURIComponent(title)}&page_size=20`,
  )
  expect(publicListResponse.status()).toBe(200)
  const publicList = (await publicListResponse.json()) as { meta: { total: number } }
  expect(publicList.meta.total).toBe(0)

  const participantContext = await newAccountContext(browser, accounts.participant)
  const page = await participantContext.newPage()

  // 1. 活动列表搜索不到已取消活动。
  await page.goto('/events')
  await page.getByPlaceholder('搜索活动标题').fill(title)
  await page.getByRole('button', { name: '查询', exact: true }).click()
  await expect(page.locator('[data-test="empty-state"]')).toBeVisible()
  await expect(page.locator('[data-test="empty-state"]')).toContainText('暂无活动')
  await expect(
    page.locator('[data-test="event-card"]').filter({ hasText: title }),
  ).toHaveCount(0)

  // 2. 我的报名仍能看到，显示已取消、原因，且无取消入口。
  await page.goto('/my/registrations')
  const myRow = page
    .locator('[data-test="my-registrations-table"] .el-table__row')
    .filter({ hasText: title })
  await expect(myRow).toBeVisible()
  await expect(myRow).toContainText('已取消')
  await expect(myRow).toContainText(cancelReason)
  await expect(myRow.locator('[data-test="cancel-registration"]')).toHaveCount(0)

  // 3. 详情页可见取消提示与原因，但无报名/取消按钮。
  await page.goto(`/events/${event.id}`)
  await expect(page.locator('[data-test="event-detail"]')).toBeVisible()
  await expect(page.locator('[data-test="event-detail"]')).toContainText('活动已取消')
  await expect(page.locator('[data-test="event-detail"]')).toContainText(cancelReason)
  await expect(page.locator('[data-test="register-button"]')).toHaveCount(0)
  await expect(page.locator('[data-test="cancel-button"]')).toHaveCount(0)

  // 4. 参与者访问管理页被路由守卫拦到 /403。
  await page.goto('/manage/audit-logs')
  await expect(page).toHaveURL(/\/403$/)
  await expect(page.locator('[data-test="forbidden-state"]')).toContainText('403')

  await page.goto(`/manage/events/${event.id}/registrations`)
  await expect(page).toHaveURL(/\/403$/)

  // 5. 直接调用审计接口也必须 403。
  const forbiddenResponse = await participantApi.raw('GET', '/audit-logs')
  expect(forbiddenResponse.status()).toBe(403)
  const forbiddenBody = (await forbiddenResponse.json()) as {
    error: { code: string }
  }
  expect(forbiddenBody.error.code).toBe('FORBIDDEN')

  // 6. 管理员操作日志：按事件 ID 查到“取消活动”，按报名 ID 查到“取消报名”。
  const adminContext = await newAccountContext(browser, accounts.admin)
  const adminPage = await adminContext.newPage()
  await adminPage.goto('/manage/audit-logs')
  await expect(adminPage.locator('[data-test="audit-table"]')).toBeVisible()

  await adminPage.getByPlaceholder('资源 ID').fill(event.id)
  await adminPage.getByRole('button', { name: '查询', exact: true }).click()
  const eventCancelRow = adminPage
    .locator('[data-test="audit-table"] .el-table__row')
    .filter({ hasText: title })
    .filter({ hasText: '取消活动' })
  await expect(eventCancelRow).toBeVisible()
  await expect(eventCancelRow).toContainText(title)

  await adminPage.getByPlaceholder('资源 ID').fill(firstRegistration.id)
  await adminPage.getByRole('button', { name: '查询', exact: true }).click()
  const registrationCancelRow = adminPage
    .locator('[data-test="audit-table"] .el-table__row')
    .filter({ hasText: title })
    .filter({ hasText: '取消报名' })
  await expect(registrationCancelRow).toBeVisible()

  await participantContext.close()
  await adminContext.close()
})
