// iPhone 15 Pro screenshots for the "feel like an app" pass (not part of the test suites):
//   SHOTS_TAG=before|after SHOTS_DIR=<dir> pnpm exec playwright test --config playwright.screens.config.js app-feel
// Each shot also logs the focused field's font size and the page width, the two things the
// pass is about. The fixture vault is the e2e one.
import { devices, test } from '@playwright/test'

// eslint-disable-next-line no-unused-vars
const { defaultBrowserType, ...iphone } = devices['iPhone 15 Pro']
test.use(iphone)

const TAG = process.env.SHOTS_TAG || 'after'
const DIR = process.env.SHOTS_DIR || '../.mobile-qa'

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
    focusedFontSize: document.activeElement
      ? getComputedStyle(document.activeElement).fontSize
      : null,
  }))
}

test('app-feel screens', async ({ page }) => {
  const shot = async (what) => {
    console.log(TAG, what, JSON.stringify(await metrics(page)))
    await page.screenshot({ path: `${DIR}/${TAG}-${what}-iphone15pro.png` })
  }

  await page.goto('/login')
  await page.getByPlaceholder('you@example.com').focus()
  await page.waitForTimeout(300)
  await shot('login-focused')

  await devLogin(page)
  await page.waitForTimeout(600)
  await shot('home')

  await page.goto('/search')
  await page.getByPlaceholder('Search titles, aliases and text…').tap()
  await page.keyboard.type('Sam')
  await page.waitForTimeout(800)
  await shot('search-focused')

  await page.goto('/drift')
  await page.waitForTimeout(2500)
  await shot('drift')
})
