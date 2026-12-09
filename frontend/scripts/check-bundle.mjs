/**
 * Production bundle check (run after `vite build`):
 *   - the reader entry (index.html plus everything it preloads) stays under ENTRY_LIMIT_KB
 *   - the three.js code is not referenced by index.html, so it only loads on /drift and /ambient
 *   - every script outside /assets carries a ?v= content stamp
 *
 *   node scripts/check-bundle.mjs            (from frontend/)
 */
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'

const ENTRY_LIMIT_KB = 320
const dist = join(process.cwd(), 'dist')
const html = readFileSync(join(dist, 'index.html'), 'utf8')
const assets = join(dist, 'assets')

const referenced = [...html.matchAll(/(?:src|href)="\/assets\/([^"]+)"/g)].map((m) => m[1])
if (!referenced.some((f) => f.endsWith('.js'))) {
  console.error('check-bundle: index.html references no script')
  process.exit(1)
}
// Every other same-origin script must carry a version, or Cloudflare's 4-hour browser cache can
// pair an old copy with new HTML (vite.config.js stamps theme-init.js).
const unversioned = [...html.matchAll(/<script[^>]*src="(\/[^"]+)"/g)]
  .map((m) => m[1])
  .filter((src) => !src.startsWith('/assets/') && !/\?v=[0-9a-f]+$/.test(src))
if (unversioned.length) {
  console.error(`check-bundle: unversioned scripts in index.html: ${unversioned.join(', ')}`)
  process.exit(1)
}
let entryBytes = 0
for (const f of referenced) entryBytes += statSync(join(assets, f)).size

const files = readdirSync(assets)
const threeChunks = files.filter((f) => {
  if (!f.endsWith('.js')) return false
  const text = readFileSync(join(assets, f), 'utf8')
  return text.includes('WebGLRenderer') || text.includes('UnrealBloomPass')
})
if (!threeChunks.length) {
  console.error('check-bundle: no chunk contains the three.js renderer; is the 3D view built?')
  process.exit(1)
}
const leaked = threeChunks.filter((f) => referenced.includes(f))
const entryKb = Math.round(entryBytes / 1024)
console.log(
  `check-bundle: entry ${entryKb} KB across ${referenced.length} files; 3D code in ${threeChunks.join(', ')}`
)
if (leaked.length) {
  console.error(
    `check-bundle: index.html preloads the 3D code (${leaked.join(', ')}); it must stay lazy`
  )
  process.exit(1)
}
if (entryKb > ENTRY_LIMIT_KB) {
  console.error(`check-bundle: entry is ${entryKb} KB, over the ${ENTRY_LIMIT_KB} KB limit`)
  process.exit(1)
}
