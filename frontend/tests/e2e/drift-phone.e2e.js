// Drift on a phone: the /drift link works before and after sign-in, the 2D graph really draws,
// and Drift is reachable from the navigation and the Home page.
import { expect, test } from '@playwright/test'

const OWNER = 'owner@example.com'

async function devLogin(page) {
  await page.getByPlaceholder('you@example.com').fill(OWNER)
  await page.getByRole('button', { name: 'Sign in as this email' }).click()
}

/** Painted pixels on the 2D canvas (sampled). Its background is transparent; nodes are opaque. */
function paintedPixels(page) {
  return page.evaluate(() => {
    const canvas = document.querySelector('.drift-root canvas')
    if (!canvas) return -1
    const { data } = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height)
    let painted = 0
    for (let i = 3; i < data.length; i += 4 * 5) if (data[i] > 0) painted++
    return painted
  })
}

function collectErrors(page) {
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  return errors
}

test('a /drift link opens Drift after sign-in and draws the 2D graph', async ({ page }) => {
  const errors = collectErrors(page)

  await page.goto('/drift')
  await expect(page).toHaveURL(/\/login\?next=(%2F|\/)drift$/)

  await devLogin(page)
  await expect(page).toHaveURL(/\/drift$/)

  // The way out, and the 2D view by default with the 3D toggle in reach.
  await expect(page.locator('[data-action="drift-back"]')).toBeVisible()
  await expect(page.getByRole('button', { name: '2D', exact: true })).toHaveClass(/bg-white\/15/)
  await expect(page.getByRole('button', { name: '3D', exact: true })).toBeVisible()

  // Not just a canvas: something is drawn on it (the race that left Safari blank).
  await expect.poll(() => paintedPixels(page), { timeout: 20_000 }).toBeGreaterThan(200)
  expect(errors).toEqual([])

  await page.locator('[data-action="drift-back"]').click()
  await expect(page).toHaveURL(/\/$/)
})

test('a signed-in phone opens /drift directly', async ({ page }) => {
  const errors = collectErrors(page)
  await page.goto('/login')
  await devLogin(page)
  await expect(page).toHaveURL(/\/$/)

  await page.goto('/drift')
  await expect(page).toHaveURL(/\/drift$/)
  await expect.poll(() => paintedPixels(page), { timeout: 20_000 }).toBeGreaterThan(200)
  expect(errors).toEqual([])
})

test('Drift is second in the bottom bar; the Home page starts with Recently changed', async ({
  page,
}) => {
  await page.goto('/login')
  await devLogin(page)
  await expect(page).toHaveURL(/\/$/)

  const bottomBar = page.locator('[data-bar="bottom"] a')
  await expect(bottomBar).toHaveText(['Home', 'Drift', 'Search', 'Diary'])
  await bottomBar.nth(1).click()
  await expect(page).toHaveURL(/\/drift$/)

  await page.goto('/')
  const first = page.locator('main section h2').first()
  await expect(first).toHaveText(/Recently changed/i)
  const box = await first.boundingBox()
  const viewport = page.viewportSize()
  expect(box.y + box.height).toBeLessThan(viewport.height) // near the top, no scrolling needed
  await expect(page.locator('[data-action="open-drift"]')).toHaveCount(0)
})
