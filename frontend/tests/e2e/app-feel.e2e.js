// Home Screen web app feel on a phone: no zoom when a field is focused (every field is 16px or
// more), the viewport and web app tags, the manifest and icons served without a login (iOS
// fetches them anonymously), the theme script allowed by the CSP, no shortcut hints on a touch
// screen, and Drift's canvas still getting touch gestures. Fixture data only.
import { expect, test } from '@playwright/test'

async function devLogin(page) {
  await page.goto('/login')
  await page.getByPlaceholder('you@example.com').fill('owner@example.com')
  await page.getByRole('button', { name: 'Sign in as this email' }).click()
  await expect(page).toHaveURL(/\/$/)
}

/** Every visible text field on the page whose computed font size is under 16px. */
function smallFields(page) {
  return page.evaluate(() =>
    [
      ...document.querySelectorAll(
        'input:not([type="checkbox"]):not([type="radio"]):not([type="range"]), textarea, select, [contenteditable="true"]'
      ),
    ]
      .filter((el) => el.getClientRects().length > 0)
      .map((el) => ({
        tag: el.tagName,
        hint: el.getAttribute('placeholder') || el.className,
        size: parseFloat(getComputedStyle(el).fontSize),
      }))
      .filter((f) => f.size < 16)
  )
}

function fieldCount(page) {
  return page.evaluate(
    () =>
      [...document.querySelectorAll('input, textarea, select, [contenteditable="true"]')].filter(
        (el) => el.getClientRects().length > 0
      ).length
  )
}

function overflow(page) {
  return page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
}

test.beforeEach(async ({ page }) => {
  // Record CSP violations (the theme bootstrap used to be an inline script the CSP blocked).
  await page.addInitScript(() => {
    window.__csp = []
    document.addEventListener('securitypolicyviolation', (e) =>
      window.__csp.push(`${e.violatedDirective} ${e.blockedURI}`)
    )
  })
})

test('viewport, web app tags and theme colours are in the page head', async ({ page }) => {
  await page.goto('/login')
  const viewport = await page.locator('meta[name="viewport"]').getAttribute('content')
  expect(viewport).toContain('width=device-width')
  expect(viewport).toContain('initial-scale=1')
  expect(viewport).toContain('maximum-scale=1')
  expect(viewport).toContain('viewport-fit=cover')
  expect(viewport).not.toContain('user-scalable')

  await expect(page.locator('link[rel="manifest"]')).toHaveAttribute(
    'href',
    '/manifest.webmanifest'
  )
  await expect(page.locator('link[rel="apple-touch-icon"]')).toHaveAttribute('sizes', '180x180')
  await expect(page.locator('meta[name="apple-mobile-web-app-capable"]')).toHaveAttribute(
    'content',
    'yes'
  )
  await expect(page.locator('meta[name="mobile-web-app-capable"]')).toHaveAttribute(
    'content',
    'yes'
  )
  await expect(page.locator('meta[name="apple-mobile-web-app-title"]')).toHaveAttribute(
    'content',
    'Knowledge'
  )
  const themes = await page
    .locator('meta[name="theme-color"]')
    .evaluateAll((els) => els.map((el) => el.getAttribute('media')))
  expect(themes).toEqual(['(prefers-color-scheme: light)', '(prefers-color-scheme: dark)'])
})

test('the manifest, icons and theme script load without signing in', async ({ playwright }) => {
  const anon = await playwright.request.newContext({ baseURL: test.info().project.use.baseURL })
  const res = await anon.get('/manifest.webmanifest')
  expect(res.status()).toBe(200)
  const manifest = await res.json()
  expect(manifest).toMatchObject({ display: 'standalone', start_url: '/', scope: '/' })
  const sizes = manifest.icons.map((i) => i.sizes)
  expect(sizes).toContain('192x192')
  expect(sizes).toContain('512x512')
  expect(manifest.icons.some((i) => i.purpose === 'maskable')).toBe(true)

  for (const path of [...manifest.icons.map((i) => i.src), '/apple-touch-icon.png']) {
    const icon = await anon.get(path)
    expect(icon.status(), path).toBe(200)
    expect(icon.headers()['content-type']).toBe('image/png')
  }
  const script = await anon.get('/theme-init.js')
  expect(script.status()).toBe(200)
  expect(script.headers()['content-type']).toContain('javascript')
  await anon.dispose()
})

test.describe('dark mode device', () => {
  test.use({ colorScheme: 'dark' })

  test('the saved-theme script runs before the app, with no CSP violation', async ({ page }) => {
    await page.goto('/login', { waitUntil: 'domcontentloaded' })
    expect(await page.evaluate(() => document.documentElement.classList.contains('dark'))).toBe(
      true
    )
    await expect(page.getByPlaceholder('you@example.com')).toBeVisible()
    expect(await page.evaluate(() => window.__csp)).toEqual([])
  })
})

test('every field is at least 16px and no page is wider than the screen', async ({ page }) => {
  await page.goto('/login')
  await expect(page.getByPlaceholder('you@example.com')).toBeVisible()
  expect(await smallFields(page)).toEqual([])

  await devLogin(page)
  const pages = [
    ['/', 'Search people'],
    ['/search', 'Search titles'],
    ['/explore', null],
    ['/diary', null],
    ['/users', 'someone@gmail.com'],
  ]
  for (const [path, placeholder] of pages) {
    await page.goto(path)
    if (placeholder) await expect(page.getByPlaceholder(placeholder).first()).toBeVisible()
    else await page.waitForLoadState('networkidle')
    expect(await fieldCount(page), path).toBeGreaterThan(0)
    expect(await smallFields(page), path).toEqual([])
    expect(await overflow(page), path).toBeLessThanOrEqual(0)
  }
  expect(await page.evaluate(() => window.__csp)).toEqual([])

  // The editor (CodeMirror, contenteditable) is off without basic-memory, so probe the rule
  // with small-text fields like the editor's and the properties panel's.
  await page.evaluate(() => {
    const box = document.createElement('div')
    box.className = 'text-xs'
    box.innerHTML =
      '<div contenteditable="true" class="text-xs">x</div><input class="input py-1 text-xs"><textarea class="text-sm"></textarea><select class="input text-xs"><option>a</option></select>'
    document.querySelector('main').prepend(box)
  })
  expect(await smallFields(page)).toEqual([])
})

test('focusing the search box does not zoom the page', async ({ page }) => {
  await devLogin(page)
  await page.goto('/search')
  const box = page.getByPlaceholder('Search titles, aliases and text…')
  await expect(box).toHaveAttribute('type', 'search')
  await expect(box).toHaveAttribute('enterkeyhint', 'search')
  await box.tap()
  await page.keyboard.type('Garden')
  const scale = await page.evaluate(() => window.visualViewport?.scale ?? 1)
  expect(scale).toBe(1)
  expect(await overflow(page)).toBeLessThanOrEqual(0)
})

test('the page does not rubber-band and controls drop the tap highlight', async ({ page }) => {
  await devLogin(page)
  const style = await page.evaluate(() => {
    const html = getComputedStyle(document.documentElement)
    const tab = getComputedStyle(document.querySelector('[data-bar="bottom"]'))
    return {
      overscroll: html.overscrollBehaviorY,
      touchAction: html.touchAction,
      tabSelect: tab.userSelect || tab.webkitUserSelect,
    }
  })
  expect(style.overscroll).toBe('none')
  expect(style.touchAction).toBe('manipulation')
  expect(style.tabSelect).toBe('none')
})

test('keyboard shortcut hints are hidden on a touch screen', async ({ page }) => {
  // Wide enough for the desktop layout (an iPad), where the ⌘K hint used to show.
  await page.setViewportSize({ width: 1024, height: 768 })
  await devLogin(page)
  const hints = page.locator('.kbd-hint')
  await expect(hints.first()).toBeAttached()
  for (const hint of await hints.all()) await expect(hint).toBeHidden()

  await page.goto('/drift')
  await expect(page.locator('.drift-root canvas').first()).toBeVisible({ timeout: 20_000 })
  for (const hint of await page.locator('.kbd-hint').all()) await expect(hint).toBeHidden()
})

test('Drift still takes touch gestures on its canvas', async ({ page }) => {
  await devLogin(page)
  await page.goto('/drift')
  const canvas = page.locator('.drift-root canvas').first()
  await expect(canvas).toBeVisible({ timeout: 20_000 })
  // The gesture libraries own the canvas: no browser panning or zooming over it.
  const touchAction = await canvas.evaluate((el) => {
    let effective = []
    for (let n = el; n; n = n.parentElement) effective.push(getComputedStyle(n).touchAction)
    return effective
  })
  expect(touchAction).toContain('none')

  // A drag pans the 2D graph: the drawing changes.
  const frame = () =>
    canvas.evaluate((el) => {
      const { data } = el.getContext('2d').getImageData(0, 0, el.width, el.height)
      let sum = 0
      for (let i = 3; i < data.length; i += 4 * 7) sum = (sum * 31 + data[i]) >>> 0
      return sum
    })
  await page.waitForTimeout(1500)
  const before = await frame()
  const box = await canvas.boundingBox()
  const x = box.x + box.width / 2
  const y = box.y + box.height / 2
  await page.mouse.move(x, y)
  await page.mouse.down()
  await page.mouse.move(x + 120, y + 80, { steps: 8 })
  await page.mouse.up()
  await expect.poll(frame, { timeout: 5_000 }).not.toBe(before)
})
