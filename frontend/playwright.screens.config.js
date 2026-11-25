// Screenshot run for docs/screenshots/mobile-nav/ (see tests/screens/). Same server as the e2e
// suite: the production build, the fixture vault and dev login. Build first: npm run build.
import { defineConfig, devices } from '@playwright/test'
import base from './playwright.config.js'

export default defineConfig({
  ...base,
  testDir: 'tests/screens',
  testMatch: '**/*.screens.js',
  retries: 0,
  reporter: 'list',
  projects: [{ name: 'iphone-webkit', use: { ...devices['iPhone 14'] } }],
})
