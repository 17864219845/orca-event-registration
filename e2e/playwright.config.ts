import { defineConfig, devices } from '@playwright/test'
import {
  BASE_URL,
  HEALTH_URL,
  NO_SERVER,
  REUSE_SERVER,
} from './support/env'

/**
 * 默认模式：先由 scripts/up-stack.sh 启动 compose（postgres → migrate → seed → api/web），
 * 等 /healthz 可访问后再执行 global-setup 与用例。
 *
 * 已有环境：E2E_NO_SERVER=1 BASE_URL=http://localhost npx playwright test
 */
const webServer = NO_SERVER
  ? undefined
  : {
      command: 'bash ./scripts/up-stack.sh',
      url: HEALTH_URL,
      timeout: 6 * 60_000,
      reuseExistingServer: REUSE_SERVER,
      ignoreHTTPSErrors: true,
      stdout: 'pipe' as const,
      stderr: 'pipe' as const,
    }

export default defineConfig({
  testDir: './tests',
  outputDir: './test-results',
  globalSetup: './global-setup.ts',
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  forbidOnly: Boolean(process.env.CI),
  globalTimeout: 20 * 60_000,
  timeout: 90_000,
  expect: {
    timeout: 10_000,
  },
  reporter: process.env.CI
    ? [
        ['list'],
        ['junit', { outputFile: 'test-results/junit.xml' }],
        ['html', { outputFolder: 'playwright-report', open: 'never' }],
      ]
    : [
        ['list'],
        ['html', { outputFolder: 'playwright-report', open: 'never' }],
      ],
  use: {
    baseURL: BASE_URL,
    ignoreHTTPSErrors: true,
    locale: 'zh-CN',
    timezoneId: 'Asia/Shanghai',
    actionTimeout: 15_000,
    navigationTimeout: 30_000,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
  webServer,
})
