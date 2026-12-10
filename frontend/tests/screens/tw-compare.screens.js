// Tailwind 3 -> 4 comparison shots: the main pages at desktop and 390px width, light and dark.
//   SHOTS_DIR=<dir> pnpm exec playwright test --config playwright.screens.config.js tw-compare
import { test } from '@playwright/test'

const DIR = process.env.SHOTS_DIR
const PAGES = [
  ['home', '/'],
  ['search', '/search?q=garden'],
  ['maps', '/maps'],
  ['map-people', '/maps/People'],
  ['diary', '/diary'],
  ['diary-day', '/diary/2026-11-21'],
  ['explore', '/explore'],
  ['note-alice', '/notes/knowledge/Alice%20Example.md'],
  ['note-home-assistant', '/notes/02-systems/Home%20Assistant.md'],
  ['users', '/users'],
  ['raw', '/raw'],
  ['raw-transcripts', '/raw/transcripts'],
  ['new', '/new'],
  ['edit', '/edit/knowledge/Garden%20Project.md'],
]
const VIEWPORTS = [
  ['desktop', { width: 1440, height: 900 }],
  ['phone', { width: 390, height: 844 }],
]

for (const theme of ['light', 'dark']) {
  for (const [vpName, viewport] of VIEWPORTS) {
    test(`${vpName} ${theme}`, async ({ browser }) => {
      test.setTimeout(300_000)
      const phone = vpName === 'phone'
      const context = await browser.newContext({
        viewport,
        deviceScaleFactor: 1,
        isMobile: phone,
        hasTouch: phone,
        colorScheme: theme,
        reducedMotion: 'reduce',
      })
      const page = await context.newPage()
      await page.addInitScript((t) => {
        try {
          localStorage.setItem('knowledge-theme', t)
        } catch {
          /* storage unavailable */
        }
      }, theme)
      const shot = (name) =>
        page.screenshot({ path: `${DIR}/${name}-${vpName}-${theme}.png`, fullPage: true })

      await page.goto('/login')
      await page.waitForTimeout(600)
      await shot('login')
      await page.getByPlaceholder('you@example.com').fill('owner@example.com')
      await page.getByRole('button', { name: 'Sign in as this email' }).click()
      await page.waitForURL(/\/$/)
      for (const [name, url] of PAGES) {
        await page.goto(url)
        await page.waitForLoadState('networkidle')
        await page.waitForTimeout(900)
        await shot(name)
      }
      await context.close()
    })
  }
}
