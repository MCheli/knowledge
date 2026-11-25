// The phone tab bar is one bar: the same box on every signed-in page (Drift and the editor
// included, and with the More sheet open), inset from the screen edges, with tabs of at least
// 44x44. Fixture vault and fixture raw folder only (scripts/e2e_server.py).
import { expect, test } from '@playwright/test'

const NOTE = '/notes/knowledge/Garden%20Project.md'
const ROUTES = [
  ['Home', '/'],
  ['Drift', '/drift'],
  ['Search', '/search?q=garden'],
  ['Diary', '/diary'],
  ['Diary day', '/diary/2026-11-23'],
  ['Maps', '/maps'],
  ['Explore', '/explore'],
  ['Raw', '/raw'],
  ['Raw file', '/raw?path=notes/readme.txt'],
  ['Note', NOTE],
  ['Editor', '/edit/knowledge/Garden%20Project.md'],
]
const SIZES = [
  { width: 390, height: 844 },
  { width: 844, height: 390 },
]

async function devLogin(page) {
  await page.goto('/login')
  await page.getByPlaceholder('you@example.com').fill('owner@example.com')
  await page.getByRole('button', { name: 'Sign in as this email' }).click()
  await expect(page).toHaveURL(/\/$/)
}

/** The bar's box and its tabs' boxes, rounded to a tenth of a pixel. */
function barGeometry(page) {
  return page.evaluate(() => {
    const round = (r) => ({
      x: Math.round(r.x * 10) / 10,
      y: Math.round(r.y * 10) / 10,
      width: Math.round(r.width * 10) / 10,
      height: Math.round(r.height * 10) / 10,
    })
    const bar = document.querySelector('[data-bar="bottom"]')
    if (!bar) return null
    // Alpha of the computed background colour: rgb(...) is opaque, rgba(..., a) or "r g b / a".
    const bg = getComputedStyle(bar).backgroundColor
    const parts = bg.match(/[\d.]+/g) || []
    const alpha = bg === 'transparent' ? 0 : parts.length >= 4 ? Number(parts[3]) : 1
    return {
      innerWidth: window.innerWidth,
      innerHeight: window.innerHeight,
      alpha,
      bar: round(bar.getBoundingClientRect()),
      tabs: [...bar.children].map((el) => ({
        text: el.textContent.trim(),
        ...round(el.getBoundingClientRect()),
      })),
    }
  })
}

for (const size of SIZES) {
  test(`${size.width}x${size.height}: the tab bar is the same box on every page`, async ({
    page,
  }) => {
    await page.setViewportSize(size)
    await devLogin(page)

    let reference = null
    for (const [label, url] of ROUTES) {
      await page.goto(url)
      // Really on that page, not redirected (the editor and Raw are gated).
      expect(new URL(page.url()).pathname, label).toBe(new URL(url, page.url()).pathname)
      const bar = page.locator('[data-bar="bottom"]')
      await expect(bar, label).toBeVisible()
      await page.waitForTimeout(300) // let the page settle (fonts, data, the Drift canvas)
      if (label === 'Editor') await expect(page.locator('.cm-editor')).toBeVisible()
      if (label === 'Raw file')
        await expect(page.getByText('readme', { exact: false }).first()).toBeVisible()
      const g = await barGeometry(page)

      // Inset from the left, right and bottom edges, fully on screen.
      expect(g.bar.x, `${label}: left inset`).toBeGreaterThanOrEqual(12)
      expect(
        g.innerWidth - (g.bar.x + g.bar.width),
        `${label}: right inset`
      ).toBeGreaterThanOrEqual(12)
      expect(g.innerHeight - (g.bar.y + g.bar.height), `${label}: bottom gap`).toBeGreaterThan(0)

      // Four tabs and More, each at least 44x44, with space between them.
      expect(g.tabs.map((t) => t.text)).toEqual(['Home', 'Drift', 'Search', 'Diary', 'More'])
      for (const t of g.tabs) {
        expect(t.width, `${label}: ${t.text} width`).toBeGreaterThanOrEqual(44)
        expect(t.height, `${label}: ${t.text} height`).toBeGreaterThanOrEqual(44)
      }
      for (let i = 1; i < g.tabs.length; i++) {
        expect(g.tabs[i].x - (g.tabs[i - 1].x + g.tabs[i - 1].width)).toBeGreaterThanOrEqual(2)
      }

      // Nearly opaque, so page text scrolling underneath doesn't show through the labels
      // (Drift keeps its own dark glass).
      if (label !== 'Drift')
        expect(g.alpha, `${label}: background alpha`).toBeGreaterThanOrEqual(0.9)

      // The same box as on the first page.
      if (!reference) reference = g.bar
      expect(g.bar, `${label}: bar box`).toEqual(reference)
    }

    // And with the More sheet open.
    await page.goto('/')
    await page.locator('[data-action="more-tab"]').click()
    await expect(page.locator('[data-sheet="more"]')).toBeVisible()
    expect((await barGeometry(page)).bar, 'More sheet open: bar box').toEqual(reference)
  })
}

/**
 * Scroll to the very bottom and measure the lowest piece of page content against the bar. Pages
 * load their data after mounting (Search's results), so keep scrolling until the height holds.
 */
function contentBottomVsBar(page) {
  return page.evaluate(async () => {
    const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
    let last = -1
    for (let i = 0; i < 20; i++) {
      const height = document.documentElement.scrollHeight
      // Instant: html has scroll-behavior: smooth, which would still be animating.
      window.scrollTo({ top: height, behavior: 'instant' })
      await sleep(250)
      if (height === last && document.documentElement.scrollHeight === height) break
      last = height
    }
    const content = document.querySelector('.page')
    let bottom = 0
    for (const el of content.querySelectorAll('*')) {
      const r = el.getBoundingClientRect()
      if (r.width > 0 && r.height > 0) bottom = Math.max(bottom, r.bottom)
    }
    return {
      bottom,
      barTop: document.querySelector('[data-bar="bottom"]').getBoundingClientRect().top,
    }
  })
}

for (const theme of ['light', 'dark']) {
  test(`${theme} theme: the bar is nearly opaque and every page scrolls clear of it`, async ({
    page,
  }) => {
    await page.addInitScript((t) => {
      try {
        localStorage.setItem('knowledge-theme', t)
      } catch {
        /* storage unavailable */
      }
    }, theme)
    await page.setViewportSize({ width: 390, height: 844 })
    await devLogin(page)
    expect(await page.evaluate(() => document.documentElement.classList.contains('dark'))).toBe(
      theme === 'dark'
    )
    for (const [label, url] of ROUTES) {
      if (label === 'Drift' || label === 'Editor') continue // full screen, no page to scroll
      await page.goto(url)
      await expect(page.locator('.page')).toBeVisible()
      await page.waitForLoadState('networkidle')
      expect((await barGeometry(page)).alpha, `${label}: background alpha`).toBeGreaterThanOrEqual(
        0.9
      )
      const m = await contentBottomVsBar(page)
      expect(m.bottom, `${label}: last line clear of the bar`).toBeLessThanOrEqual(m.barTop)
    }
  })
}
