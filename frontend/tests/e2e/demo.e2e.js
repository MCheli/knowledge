// The public demo end to end: enter as the persona, search, follow links, read the diary and
// edit a note. Runs only against a demo deployment (skipped in the normal e2e run):
//   uv run --project backend python scripts/demo_server.py 8792 &   then   E2E_DEMO=1 E2E_BASE_URL=http://127.0.0.1:8792
// or against the live demo with E2E_BASE_URL=https://knowledge-demo.markcheli.com.
import { expect, test } from '@playwright/test'

test.skip(!process.env.E2E_DEMO, 'needs a demo deployment (E2E_DEMO=1 and E2E_BASE_URL)')

async function enter(page) {
  await page.goto('/login')
  await expect(page.getByText('Live demo', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: /Sign in with Google/ })).toHaveCount(0)
  await page.getByTestId('enter-demo').click()
  await expect(page).toHaveURL(/\/$/)
  await expect(page.getByTestId('demo-banner').first()).toBeVisible()
}

test('enter, search, follow links and read the diary', async ({ page }) => {
  await enter(page)
  await page.goto('/search?q=sourdough')
  await expect(page.getByRole('link', { name: /Sourdough/ }).first()).toBeVisible()

  await page.goto('/notes/knowledge/Wren%20Okafor.md')
  await expect(page.getByRole('heading', { name: 'Wren Okafor', level: 1 })).toBeVisible()
  await page.getByRole('link', { name: 'Biscuit' }).first().click()
  await expect(page).toHaveURL(/Biscuit/)
  await expect(page.getByRole('heading', { name: 'Biscuit', level: 1 })).toBeVisible()

  await page.goto('/diary')
  await expect(page.locator('a[href^="/diary/20"]').first()).toBeVisible()
  await page.locator('a[href^="/diary/20"]').first().click()
  await expect(page.getByRole('heading', { name: 'Summary' })).toBeVisible()
})

test('edit a note and see the change', async ({ page }) => {
  await enter(page)
  const line = `Checked by the demo test at ${Date.now()}.`
  // Not a knowledge note: their last section is the Diary list, which hides what's typed there.
  await page.goto('/notes/01-about-me/Claudius%20Banks.md')
  await page.locator('[data-action="edit"]').first().click()
  await expect(page).toHaveURL(/\/edit\//)
  const editor = page.locator('.cm-content')
  await editor.click()
  await page.keyboard.press('ControlOrMeta+End')
  await page.keyboard.press('Enter')
  await page.keyboard.type(line)
  await page.locator('[data-action="save"]').click()
  await expect(page).toHaveURL(/\/notes\//)
  await page.reload()
  await expect(page.getByText(line)).toBeVisible()
})

test('no user admin, no raw files, no API keys', async ({ page, request }) => {
  await enter(page)
  await expect(page.getByRole('link', { name: 'Users' })).toHaveCount(0)
  await page.goto('/users')
  await expect(page).toHaveURL(/\/$/)
  const cookies = await page.context().cookies()
  const headers = { cookie: cookies.map((c) => `${c.name}=${c.value}`).join('; ') }
  expect((await request.post('/api/api-keys', { headers, data: { name: 'x' } })).status()).toBe(403)
  expect((await request.get('/api/raw/list', { headers })).status()).toBe(404)
})
