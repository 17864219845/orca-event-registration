import { expect, test } from '@playwright/test'
import { loadAccounts } from '../support/accounts'
import {
  eventWindow,
  toUiDateTime,
  uniqueSuffix,
} from '../support/data'
import {
  expectToast,
  fillDateTime,
  formItem,
  loginViaUi,
  newAccountContext,
  newAnonymousContext,
  selectFormOption,
} from '../support/ui'

/**
 * E2E-1 / 产品主流程：
 * 管理员登录 → 新建分类 → 新建活动 → 发布 → 参与者详情报名 → 我的报名可见。
 */
test('E2E-1 管理员创建分类与活动、发布后参与者报名并在我的报名可见', async ({ browser }) => {
  const accounts = loadAccounts()
  const suffix = uniqueSuffix()
  const categoryName = `E2E分类-${suffix}`
  const title = `E2E活动-${suffix}`
  const description = `由 Playwright 创建，运行标识 ${suffix}`
  const { start, end, deadline } = eventWindow()

  const adminContext = await newAnonymousContext(browser)
  const adminPage = await adminContext.newPage()
  await loginViaUi(adminPage, accounts.admin)

  // 1. 管理员创建分类
  await adminPage.goto('/manage/categories')
  await adminPage.getByRole('button', { name: '新建分类', exact: true }).click()
  const drawer = adminPage.locator('.el-drawer:visible')
  await expect(drawer).toBeVisible()
  await formItem(adminPage, '名称').locator('input').first().fill(categoryName)
  await drawer.locator('textarea').fill(description)
  await drawer.getByRole('button', { name: '保存', exact: true }).click()
  await expectToast(adminPage, '分类已创建')
  await expect(
    adminPage.locator('.el-table__row').filter({ hasText: categoryName }),
  ).toBeVisible()

  // 2. 管理员创建草稿活动
  await adminPage.goto('/manage/events/new')
  await adminPage.getByPlaceholder('请输入活动标题').fill(title)
  await selectFormOption(adminPage, '分类', categoryName)
  await adminPage.getByPlaceholder('可选，最多 5000 字').fill(description)
  await fillDateTime(adminPage, '选择开始时间', toUiDateTime(start))
  await fillDateTime(adminPage, '选择结束时间', toUiDateTime(end))
  await adminPage.getByPlaceholder('请输入活动地点').fill(`E2E 场地 ${suffix}`)
  await fillDateTime(adminPage, '选择报名截止时间', toUiDateTime(deadline))
  await formItem(adminPage, '名额').locator('input').fill('5')
  await adminPage.locator('[data-test="save-event"]').click()
  await expect(adminPage).toHaveURL(/\/manage\/events$/)

  // 3. 管理员发布活动
  await adminPage.getByPlaceholder('搜索活动标题').fill(title)
  await adminPage.getByRole('button', { name: '查询', exact: true }).click()
  const manageRow = adminPage
    .locator('[data-test="event-manage-table"] .el-table__row')
    .filter({ hasText: title })
  await expect(manageRow).toBeVisible()
  await manageRow.getByRole('button', { name: '发布', exact: true }).click()
  const publishDialog = adminPage.locator('.el-message-box')
  await expect(publishDialog).toBeVisible()
  await publishDialog.getByRole('button', { name: '确认发布', exact: true }).click()
  await expectToast(adminPage, '活动已发布')
  await expect(manageRow.locator('.el-tag').filter({ hasText: '已发布' })).toBeVisible()

  // 4. 参与者从活动列表进入详情并报名
  const participantContext = await newAccountContext(browser, accounts.participant)
  const participantPage = await participantContext.newPage()
  await participantPage.goto('/events')
  await participantPage.getByPlaceholder('搜索活动标题').fill(title)
  await participantPage.getByRole('button', { name: '查询', exact: true }).click()
  const card = participantPage.locator('[data-test="event-card"]').filter({ hasText: title })
  await expect(card).toBeVisible()
  await card.getByRole('button', { name: '查看详情', exact: true }).click()
  await expect(participantPage.locator('[data-test="event-detail"]')).toBeVisible()

  await participantPage.locator('[data-test="register-button"]').click()
  await participantPage.getByRole('button', { name: '确认报名', exact: true }).click()
  await expectToast(participantPage, '报名成功')
  await expect(participantPage.locator('[data-test="register-button"]')).toHaveText('已报名')
  await expect(participantPage.locator('[data-test="capacity-bar"]')).toContainText('1 / 5')

  // 5. 我的报名中可检索到该活动
  await participantPage.goto('/my/registrations')
  const myRow = participantPage
    .locator('[data-test="my-registrations-table"] .el-table__row')
    .filter({ hasText: title })
  await expect(myRow).toBeVisible()
  await expect(myRow).toContainText('已报名')
  await expect(myRow.locator('[data-test="cancel-registration"]')).toBeVisible()

  await participantContext.close()
  await adminContext.close()
})
