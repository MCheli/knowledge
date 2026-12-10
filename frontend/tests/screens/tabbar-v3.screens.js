// after-v3 screenshots of the nearly opaque tab bar, light and dark, for docs/screenshots/mobile-nav/:
//   pnpm exec playwright test --config playwright.screens.config.js tabbar-v3
import { test } from '@playwright/test'

const DIR = process.env.SHOTS_DIR || '../docs/screenshots/mobile-nav'

for (const theme of ['light', 'dark']) {
  test(`after-v3 ${theme}`, async ({ page }) => {
    await page.addInitScript((t) => {
      try {
        localStorage.setItem('knowledge-theme', t)
      } catch {
        /* storage unavailable */
      }
    }, theme)
    await page.setViewportSize({ width: 390, height: 844 })
    await page.goto('/login')
    await page.getByPlaceholder('you@example.com').fill('owner@example.com')
    await page.getByRole('button', { name: 'Sign in as this email' }).click()
    await page.waitForURL(/\/$/)
    const shot = (what) =>
      page.screenshot({ path: `${DIR}/after-v3-${what}-portrait-390x844-${theme}.png` })

    // The diary day as before: its timeline table sits right under the bar.
    await page.goto('/diary/2026-11-23')
    await page.getByRole('heading', { level: 1 }).waitFor()
    await page.waitForTimeout(600)
    await shot('diary-day')

    await page.goto('/')
    await page.waitForTimeout(800)
    await shot('home')
  })
}
