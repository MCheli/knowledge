// Phone layout and navigation: no sideways overflow, bars edge to edge (portrait, landscape and
// after a rotation), every section the role allows reachable through the tabs or More, and long
// metadata shown as a block instead of a stretched pill. Fixture data only: the diary day
// 2026-11-23 comes from tests/fixtures/e2e-extra (a long "unavailable" value, a long URL, a
// table and a long code line).
import { expect, test } from '@playwright/test'

const DAY = '/diary/2026-11-23'
const PORTRAIT = [
  { width: 375, height: 667 },
  { width: 390, height: 844 },
  { width: 430, height: 932 },
]
const LANDSCAPE = [
  { width: 844, height: 390 },
  { width: 932, height: 430 },
]

const TABS = [
  ['Home', /\/$/],
  ['Drift', /\/drift$/],
  ['Search', /\/search/],
  ['Diary', /\/diary/],
]
const MORE = {
  owner: [
    ['Maps', /\/maps$/],
    ['Explore', /\/explore$/],
    ['Users', /\/users$/],
    ['Raw files', /\/raw$/],
    ['New note', /\/new$/],
  ],
  viewer: [
    ['Maps', /\/maps$/],
    ['Explore', /\/explore$/],
    ['Request edit access', /\/request-access$/],
  ],
}

async function devLogin(page, email = 'owner@example.com') {
  await page.goto('/login')
  await page.getByPlaceholder('you@example.com').fill(email)
  await page.getByRole('button', { name: 'Sign in as this email' }).click()
  await expect(page).toHaveURL(/\/$/)
}

/** Sideways overflow, and the phone bars' and content's boxes against the viewport. */
function layout(page) {
  return page.evaluate(() => {
    const probe = document.createElement('div')
    probe.style.cssText =
      'position:fixed;left:0;top:0;padding-left:env(safe-area-inset-left);padding-right:env(safe-area-inset-right)'
    document.body.appendChild(probe)
    const cs = getComputedStyle(probe)
    const insets = parseFloat(cs.paddingLeft) + parseFloat(cs.paddingRight)
    probe.remove()
    const box = (sel) => {
      const el = document.querySelector(sel)
      if (!el) return null
      const r = el.getBoundingClientRect()
      return { left: r.left, right: r.right, width: r.width, top: r.top, bottom: r.bottom }
    }
    const page = document.querySelector('.page')
    return {
      innerWidth: window.innerWidth,
      innerHeight: window.innerHeight,
      scrollWidth: document.documentElement.scrollWidth,
      bodyScrollWidth: document.body.scrollWidth,
      pageOverflow: page ? page.scrollWidth - page.clientWidth : 0,
      insets,
      top: box('[data-bar="top"]'),
      main: box('main'),
      page: box('.page'),
      bottom: box('[data-bar="bottom"]'),
      sidebarShown: !!document.querySelector('aside')?.offsetWidth,
      tabs: [...document.querySelectorAll('[data-bar="bottom"] > *')].map((el) => {
        const r = el.getBoundingClientRect()
        return { text: el.textContent.trim(), left: r.left, right: r.right }
      }),
    }
  })
}

function expectPhoneLayout(m) {
  // No sideways scrolling anywhere, and nothing inside the page content wider than its box.
  expect(m.scrollWidth).toBeLessThanOrEqual(m.innerWidth)
  expect(m.bodyScrollWidth).toBeLessThanOrEqual(m.innerWidth)
  expect(m.pageOverflow).toBeLessThanOrEqual(0)
  expect(m.sidebarShown).toBe(false)
  // Header and content run edge to edge (their padding absorbs the safe areas).
  for (const bar of [m.top, m.main]) {
    expect(bar).not.toBeNull()
    expect(bar.left).toBeLessThanOrEqual(0.5)
    expect(bar.width).toBeGreaterThanOrEqual(m.innerWidth - m.insets - 0.5)
    expect(bar.right).toBeLessThanOrEqual(m.innerWidth + 0.5)
  }
  expect(m.page.width).toBeLessThanOrEqual(m.innerWidth)
  // The tab bar floats: inset at least 12 px from the sides, above the bottom edge.
  expect(m.bottom).not.toBeNull()
  expect(m.bottom.left).toBeGreaterThanOrEqual(12)
  expect(m.bottom.right).toBeLessThanOrEqual(m.innerWidth - 12)
  expect(m.bottom.bottom).toBeLessThan(m.innerHeight)
  // Four tabs and More, all on screen.
  expect(m.tabs.map((t) => t.text)).toEqual(['Home', 'Drift', 'Search', 'Diary', 'More'])
  for (const t of m.tabs) {
    expect(t.left).toBeGreaterThanOrEqual(-0.5)
    expect(t.right).toBeLessThanOrEqual(m.innerWidth + 0.5)
  }
}

async function expectLongMetadataAsBlock(page) {
  const block = page.locator('[data-property-block="unavailable"]')
  await expect(block).toBeVisible()
  await expect(block.locator('dt')).toHaveText(/unavailable/i)
  const shape = await block.evaluate((el) => {
    const r = el.getBoundingClientRect()
    const content = el.closest('article').getBoundingClientRect()
    return {
      radius: parseFloat(getComputedStyle(el).borderTopLeftRadius),
      width: r.width,
      contentWidth: content.width,
      inChip: !!el.closest('.chip'),
    }
  })
  expect(shape.inChip).toBe(false)
  expect(shape.radius).toBeLessThanOrEqual(12) // a card corner, not a pill
  expect(shape.width).toBeGreaterThanOrEqual(shape.contentWidth - 1) // the full content width
  // Short values stay pills.
  const weather = page.locator('.chip', { hasText: 'Weather' })
  await expect(weather).toBeVisible()
  const pill = await weather.evaluate((el) => ({
    radius: parseFloat(getComputedStyle(el).borderTopLeftRadius),
    height: el.getBoundingClientRect().height,
  }))
  expect(pill.radius).toBeGreaterThanOrEqual(pill.height / 2 - 1)
  expect(pill.height).toBeLessThan(40) // one line
}

async function openDay(page) {
  await page.goto(DAY)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/November 23, 2026/)
}

/** Every destination: the tabs directly, the rest through the More sheet. */
async function expectAllReachable(page, role) {
  for (const [label, url] of TABS) {
    const tab = page.locator('[data-bar="bottom"] a', { hasText: label })
    await expect(tab).toBeInViewport()
    await tab.click()
    await expect(page).toHaveURL(url)
  }
  for (const [label, url] of MORE[role]) {
    await page.locator('[data-action="more-tab"]').click()
    const sheet = page.locator('[data-sheet="more"]')
    await expect(sheet).toBeVisible()
    const link = sheet.locator('a', { hasText: label })
    await link.scrollIntoViewIfNeeded()
    await expect(link).toBeInViewport()
    await link.click()
    await expect(page).toHaveURL(url)
    await expect(sheet).toBeHidden()
  }
  // Owner-only places stay out of a viewer's sheet; theme and account are always there.
  await page.locator('[data-action="more-tab"]').click()
  const sheet = page.locator('[data-sheet="more"]')
  if (role === 'viewer') await expect(sheet).not.toContainText('Users')
  await expect(sheet.locator('[data-action="theme-toggle"]')).toBeVisible()
  const signOut = sheet.locator('[data-action="sign-out"]')
  await signOut.scrollIntoViewIfNeeded()
  await expect(signOut).toBeInViewport()
  // The sheet fits above the tab bar.
  const sheetBox = await sheet.boundingBox()
  const barBox = await page.locator('[data-bar="bottom"]').boundingBox()
  expect(sheetBox.y).toBeGreaterThanOrEqual(0)
  expect(sheetBox.y + sheetBox.height).toBeLessThanOrEqual(barBox.y + 0.5)
  await page.keyboard.press('Escape')
  await expect(sheet).toBeHidden()
}

for (const size of [...PORTRAIT, ...LANDSCAPE]) {
  const name = `${size.width}x${size.height}`
  test(`${name}: diary day fits the screen, metadata is a block, every section reachable`, async ({
    page,
  }) => {
    await page.setViewportSize(size)
    await devLogin(page)
    await openDay(page)
    expectPhoneLayout(await layout(page))
    await expectLongMetadataAsBlock(page)
    await expectAllReachable(page, 'owner')
    // Home fits too.
    await page.goto('/')
    await expect(page.getByRole('heading', { name: 'Recently changed' })).toBeVisible()
    expectPhoneLayout(await layout(page))
  })
}

test('a viewer reaches every section their role allows, and nothing owner-only', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await devLogin(page, 'viewer@example.com')
  await expectAllReachable(page, 'viewer')
})

test('rotating from portrait to landscape reflows: nothing stays clipped', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await devLogin(page)
  await openDay(page)
  expectPhoneLayout(await layout(page))

  await page.setViewportSize({ width: 844, height: 390 })
  await expect.poll(async () => (await layout(page)).top?.width).toBeGreaterThan(800)
  expectPhoneLayout(await layout(page))
  await expectLongMetadataAsBlock(page)

  // And back again.
  await page.setViewportSize({ width: 390, height: 844 })
  await expect.poll(async () => (await layout(page)).top?.width).toBeLessThan(400)
  expectPhoneLayout(await layout(page))
})

test('the tab bar never overflows, down to 320 px wide', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 568 })
  await devLogin(page)
  await openDay(page)
  expectPhoneLayout(await layout(page))
})

test('long metadata is a block on desktop too', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 })
  await devLogin(page)
  await openDay(page)
  await expectLongMetadataAsBlock(page)
  const m = await layout(page)
  expect(m.sidebarShown).toBe(true)
  expect(m.scrollWidth).toBeLessThanOrEqual(m.innerWidth)
})

test('leaving Diary before its calendar loads is not undone', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await devLogin(page)
  // The race on a slow phone: the calendar answers while the tap on Maps is still navigating
  // (its page chunk still loading). Hold both, then let the calendar through first.
  const gate = () => {
    let open
    const p = new Promise((resolve) => (open = resolve))
    return { p, open }
  }
  const calendar = gate()
  const mapsChunk = gate()
  let mapsRequested = false
  await page.route('**/api/diary/calendar**', async (route) => {
    await calendar.p
    await route.continue()
  })
  await page.route('**/assets/MapsView-*.js', async (route) => {
    mapsRequested = true
    await mapsChunk.p
    await route.continue()
  })
  await page.locator('[data-bar="bottom"] a', { hasText: 'Diary' }).click()
  await expect(page).toHaveURL(/\/diary$/)
  await page.locator('[data-action="more-tab"]').click()
  await page.locator('[data-sheet="more"] a', { hasText: 'Maps' }).click()
  await expect.poll(() => mapsRequested).toBe(true)
  calendar.open()
  await page.waitForResponse('**/api/diary/calendar**')
  await page.waitForTimeout(300)
  mapsChunk.open()
  await expect(page).toHaveURL(/\/maps$/)
  await page.waitForTimeout(800)
  await expect(page).toHaveURL(/\/maps$/)
})

test('the login page has no sideways overflow on a phone', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 667 })
  await page.goto('/login')
  await expect(page.getByPlaceholder('you@example.com')).toBeVisible()
  const m = await layout(page)
  expect(m.scrollWidth).toBeLessThanOrEqual(m.innerWidth)
})
