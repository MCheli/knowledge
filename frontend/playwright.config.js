// Phone-width end-to-end checks (npm run test:e2e). They drive the production build served by
// the real backend (scripts/e2e_server.py: fixture vault, dev login), emulating an iPhone on
// WebKit (Safari's engine) and on Chromium. Build first: npm run build.
import { defineConfig, devices } from '@playwright/test'

const port = Number(process.env.E2E_PORT || 8791)
const baseURL = process.env.E2E_BASE_URL || `http://127.0.0.1:${port}`
const python = process.env.E2E_PYTHON || 'python3'

export default defineConfig({
  testDir: 'tests/e2e',
  testMatch: '**/*.e2e.js',
  timeout: 60_000,
  expect: { timeout: 15_000 },
  retries: process.env.CI ? 1 : 0,
  workers: 1, // one backend, one SQLite app database
  reporter: process.env.CI ? 'github' : 'list',
  use: { baseURL, trace: 'retain-on-failure' },
  projects: [
    { name: 'iphone-webkit', use: { ...devices['iPhone 14'] } },
    { name: 'iphone-chromium', use: { ...devices['iPhone 14'], browserName: 'chromium' } },
    // The web app checks also on the newest and the smallest supported iPhone.
    { name: 'iphone15pro-webkit', testMatch: 'app-feel.e2e.js', use: devices['iPhone 15 Pro'] },
    { name: 'iphonese-webkit', testMatch: 'app-feel.e2e.js', use: devices['iPhone SE'] },
  ],
  webServer: process.env.E2E_BASE_URL
    ? undefined
    : {
        command: `${python} ../scripts/e2e_server.py ${port}`,
        url: `${baseURL}/api/health`,
        reuseExistingServer: true,
        timeout: 120_000,
      },
})
