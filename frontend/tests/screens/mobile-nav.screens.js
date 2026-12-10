// Phone screenshots for docs/screenshots/mobile-nav/ (not part of the test suites):
//   pnpm exec playwright test --config playwright.screens.config.js
// SHOTS_TAG names the set (before/after); the fixture vault is the e2e one.
import { test } from '@playwright/test'

const TAG = process.env.SHOTS_TAG || 'after'
const DIR = process.env.SHOTS_DIR || '../docs/screenshots/mobile-nav'
const SIZES = [
  { name: 'portrait-390x844', width: 390, height: 844 },
  { name: 'landscape-844x390', width: 844, height: 390 },
]

async function devLogin(page) {
  await page.goto('/login')
  await page.getByPlaceholder('you@example.com').fill('owner@example.com')
  await page.getByRole('button', { name: 'Sign in as this email' }).click()
  await page.waitForURL(/\/$/)
}

function metrics(page) {
  return page.evaluate(() => ({
    innerWidth: window.innerWidth,
    scrollWidth: document.documentElement.scrollWidth,
  }))
}

/** The More sheet, or the old ••• menu; false when neither shows (the old landscape sidebar). */
async function openMore(page) {
  for (const sel of ['[data-action="more-tab"]', '[data-action="phone-menu"]']) {
    const control = page.locator(sel)
    if (await control.isVisible()) {
      await control.click()
      await page.waitForTimeout(400)
      return true
    }
  }
  return false
}

for (const size of SIZES) {
  test(`screens ${size.name}`, async ({ page }) => {
    await page.setViewportSize({ width: size.width, height: size.height })
    await devLogin(page)
    const shot = (what) =>
      page.screenshot({ path: `${DIR}/${TAG}-${what}-${size.name}.png`, fullPage: false })

    await page.goto('/diary/2026-11-23')
    await page.getByRole('heading', { level: 1 }).waitFor()
    await page.waitForTimeout(400)
    console.log(TAG, size.name, 'diary', JSON.stringify(await metrics(page)))
    await shot('diary-day')

    await page.goto('/')
    await page.waitForTimeout(600)
    console.log(TAG, size.name, 'home', JSON.stringify(await metrics(page)))
    await shot('home')

    if (await openMore(page)) await shot('more')

    // Drift, with the same tab bar as every other page.
    await page.goto('/drift')
    await page.locator('.drift-root canvas').waitFor()
    await page.waitForTimeout(2500)
    await shot('drift')
  })
}
