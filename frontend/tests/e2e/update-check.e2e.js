// A deploy reaches the installed web app: when the app comes back to the foreground and / names
// a newer entry script than the one running, it reloads by itself, or, with a form in progress,
// shows a banner and reloads once nothing is in progress. The newer build is faked by rewriting
// the update check's fetch of /; the page itself keeps loading the real build. Fixture data only.
import { expect, test } from '@playwright/test'

async function devLogin(page) {
  await page.goto('/login')
  await page.getByPlaceholder('you@example.com').fill('owner@example.com')
  await page.getByRole('button', { name: 'Sign in as this email' }).click()
  await expect(page).toHaveURL(/\/$/)
}

/** Serve the update check (a fetch of /) HTML that names a newer entry script. */
async function fakeNewerBuild(page) {
  await page.route(
    (url) => url.pathname === '/',
    async (route) => {
      if (route.request().resourceType() !== 'fetch') return route.continue()
      const response = await route.fetch()
      const body = (await response.text()).replace(
        /\/assets\/index-[\w-]+\.js/,
        '/assets/index-NEWER.js'
      )
      return route.fulfill({ response, body })
    }
  )
}

/** Bring the app back to the foreground, past the 30 s check throttle. */
async function comeBack(page) {
  await page.clock.fastForward('00:31')
  await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
}

// null while a reload is under way (no page to ask).
const sameDocument = (page) => page.evaluate(() => window.__sameDocument === true).catch(() => null)

// A routed check still running when a test ends fails the run outside any test ("route.fetch:
// Test ended"): let running handlers finish first.
test.afterEach(async ({ page }) => {
  await page.unrouteAll({ behavior: 'wait' })
})

test.beforeEach(async ({ page }) => {
  await page.clock.install()
  await devLogin(page)
  await page.evaluate(() => (window.__sameDocument = true))
})

test('reloads to the new build when nothing is in progress', async ({ page }) => {
  await fakeNewerBuild(page)
  await comeBack(page)
  await expect.poll(() => sameDocument(page)).toBe(false)
  await expect(page).toHaveURL(/\/$/)
  // The reloaded page still sees the fake build, so it would reload again: the loop guard stops
  // that and shows the banner instead.
  await expect(page.getByTestId('update-banner')).toBeVisible()
  expect(await sameDocument(page)).toBe(false)
})

test('shows the banner while a form is in progress, then reloads when it is closed', async ({
  page,
}) => {
  await page.goto('/new')
  await page.evaluate(() => (window.__sameDocument = true))
  await page.locator('[data-field="title"]').fill('Half-typed note')
  await page.locator('h1').first().click() // the field loses focus; its text is still unsaved
  await fakeNewerBuild(page)
  await comeBack(page)

  const banner = page.getByTestId('update-banner')
  await expect(banner).toBeVisible()
  await expect(banner).toContainText('New version available')
  await expect(banner.getByRole('button', { name: 'Refresh' })).toBeVisible()
  expect(await sameDocument(page)).toBe(true)
  await expect(page.locator('[data-field="title"]')).toHaveValue('Half-typed note')

  // Leave the form (no unsaved text on the page any more), then come back to the app.
  await page.evaluate(() => window.history.pushState({}, '', '/'))
  await page.evaluate(() => window.dispatchEvent(new PopStateEvent('popstate')))
  await expect(page.locator('[data-field="title"]')).toHaveCount(0)
  await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
  await expect.poll(() => sameDocument(page)).toBe(false)
  // The reloaded page checks again at once (through the route) and still sees the fake build:
  // wait for that check to end in the loop guard's banner, so the test doesn't end mid-check.
  await expect(page.getByTestId('update-banner')).toBeVisible()
})
