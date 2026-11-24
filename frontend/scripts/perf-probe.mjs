/**
 * Drive a Chrome started with --remote-debugging-port to measure Drift's frame rate and take a
 * screenshot, over the DevTools protocol (no extra dependencies; Node 22+).
 *
 *   open -na "Google Chrome" --args --user-data-dir=/tmp/drift-chrome --remote-debugging-port=9333 \
 *     --remote-allow-origins='*' --no-first-run --window-size=1600,1000 about:blank
 *   node scripts/perf-probe.mjs --url http://localhost:5174/drift --login owner@example.com \
 *     --seconds 15 --shot ../data/shots/drift.png [--port 9333] [--js "<expression>"] [--close]
 *
 * --login posts the dev login from the page's origin first (dev servers only). The page exposes
 * window.__driftScene in dev builds; the probe reports renderer draw calls from it when present.
 */
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname } from 'node:path'

const args = Object.fromEntries(
  process.argv
    .slice(2)
    .map((a, i, all) =>
      a.startsWith('--')
        ? [a.slice(2), all[i + 1]?.startsWith('--') || all[i + 1] == null ? true : all[i + 1]]
        : null
    )
    .filter(Boolean)
)
const port = Number(args.port || 9333)
const url = args.url
if (!url) {
  console.error(
    'usage: perf-probe --url <url> [--login email] [--seconds n] [--shot file] [--js expr] [--close]'
  )
  process.exit(2)
}
const seconds = Number(args.seconds || 10)

async function cdp() {
  const list = await fetch(`http://127.0.0.1:${port}/json/list`).then((r) => r.json())
  let page = list.find((t) => t.type === 'page')
  if (!page)
    page = await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: 'PUT' }).then(
      (r) => r.json()
    )
  const ws = new WebSocket(page.webSocketDebuggerUrl)
  await new Promise((res, rej) => {
    ws.onopen = res
    ws.onerror = rej
  })
  let id = 0
  const pending = new Map()
  const events = []
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data)
    if (msg.id && pending.has(msg.id)) {
      const { res, rej } = pending.get(msg.id)
      pending.delete(msg.id)
      msg.error ? rej(new Error(msg.error.message)) : res(msg.result)
    } else if (msg.method) events.push(msg)
  }
  const send = (method, params = {}) =>
    new Promise((res, rej) => {
      const myId = ++id
      pending.set(myId, { res, rej })
      ws.send(JSON.stringify({ id: myId, method, params }))
    })
  const evaluate = async (expression) => {
    const r = await send('Runtime.evaluate', {
      expression,
      awaitPromise: true,
      returnByValue: true,
    })
    if (r.exceptionDetails)
      throw new Error(
        r.exceptionDetails.text + ' ' + (r.exceptionDetails.exception?.description || '')
      )
    return r.result.value
  }
  return { send, evaluate, events, close: () => ws.close(), page }
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const c = await cdp()
await c.send('Runtime.enable')
await c.send('Page.enable')
await c.send('Log.enable')

if (args.mobile) {
  // Emulate a phone (iPhone-ish viewport, touch, DPR 3) before loading the page.
  await c.send('Emulation.setDeviceMetricsOverride', {
    width: 390,
    height: 844,
    deviceScaleFactor: 3,
    mobile: true,
  })
  await c.send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 })
  await c.send('Emulation.setUserAgentOverride', {
    userAgent:
      'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1',
  })
} else {
  await c.send('Emulation.clearDeviceMetricsOverride').catch(() => {})
  await c.send('Emulation.setTouchEmulationEnabled', { enabled: false }).catch(() => {})
}
const origin = new URL(url).origin
if (args.login) {
  await c.send('Page.navigate', { url: origin + '/login' })
  await sleep(1500)
  const status = await c.evaluate(
    `fetch('/api/auth/dev-login',{method:'POST',headers:{'Content-Type':'application/json'},credentials:'include',body:JSON.stringify({email:${JSON.stringify(args.login)}})}).then(r=>r.status)`
  )
  console.log(`dev login: ${status}`)
}
if (args.stay) {
  // Keep the page as it is (tune values with --eval without re-simulating the layout).
} else if (args['ambient-key']) {
  // Mint a throwaway ambient key inside the page and open /ambient with it in the fragment.
  // The key never leaves the browser (not printed, not written to disk).
  const ok = await c.evaluate(
    `fetch('/api/api-keys',{method:'POST',headers:{'Content-Type':'application/json'},credentials:'include',body:JSON.stringify({name:'perf probe'})})
      .then(r=>r.json()).then(k=>{ sessionStorage.setItem('perf-probe-key', k.key); return !!k.key })`
  )
  console.log(`ambient key minted: ${ok}`)
  await c.evaluate(
    `location.href = ${JSON.stringify(url)} + '#key=' + sessionStorage.getItem('perf-probe-key') + ${JSON.stringify(args['ambient-key'] === true ? '' : '&' + args['ambient-key'])}; true`
  )
  await sleep(2500)
} else {
  await c.send('Page.navigate', { url })
}
await sleep(2500)

// Wait for the graph to appear (dev hook) and the first layout to settle, up to 40 s.
const t0 = Date.now()
let ready = false
while (Date.now() - t0 < 40000) {
  ready = await c.evaluate(
    `!!(window.__driftScene && window.__driftScene.graph) && !window.__driftScene.isSimulating()`
  )
  if (ready) break
  await sleep(1000)
}
console.log(
  ready
    ? `scene ready after ${((Date.now() - t0) / 1000).toFixed(1)}s`
    : 'scene not ready (measuring anyway)'
)
if (args.js) console.log('js:', JSON.stringify(await c.evaluate(args.js)))
if (args.click) {
  // --click x,y[;x,y...] or node:<title>: real pointer events, a second apart, then settle.
  for (const pair of String(args.click).split(';')) {
    let x, y
    if (pair.startsWith('node:')) {
      const title = pair.slice(5)
      const pos = await c.evaluate(`(() => {
        const s = window.__driftScene; const n = s.graph.graphData().nodes.find(n => n.title === ${JSON.stringify(title)})
        if (!n) return null
        const p = s.graph.graph2ScreenCoords(n.x, n.y, n.z); return [p.x, p.y]
      })()`)
      if (!pos) {
        console.log(`click: node ${title} not found`)
        continue
      }
      ;[x, y] = pos.map(Math.round)
      console.log(`click: ${title} at ${x},${y}`)
    } else [x, y] = pair.split(',').map(Number)
    await c.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y })
    await sleep(300)
    await c.send('Input.dispatchMouseEvent', {
      type: 'mousePressed',
      x,
      y,
      button: 'left',
      clickCount: 1,
    })
    await c.send('Input.dispatchMouseEvent', {
      type: 'mouseReleased',
      x,
      y,
      button: 'left',
      clickCount: 1,
    })
    await sleep(1000)
  }
}
if (args.wait) await sleep(Number(args.wait) * 1000)

const stats = await c.evaluate(`new Promise((resolve) => {
  const frames = []; let last = performance.now(); const start = last; let count = 0
  function tick() {
    const now = performance.now(); frames.push(now - last); last = now; count++
    if (now - start < ${seconds * 1000}) requestAnimationFrame(tick)
    else {
      frames.shift(); frames.sort((a, b) => a - b)
      const pct = (p) => frames[Math.min(frames.length - 1, Math.floor(frames.length * p))]
      const s = window.__driftScene
      resolve({
        fps: Math.round((count / ((now - start) / 1000)) * 10) / 10,
        frame_ms_p50: Math.round(pct(0.5) * 100) / 100,
        frame_ms_p95: Math.round(pct(0.95) * 100) / 100,
        frame_ms_max: Math.round(frames[frames.length - 1] * 100) / 100,
        dpr: window.devicePixelRatio,
        size: [innerWidth, innerHeight],
        renderer: s && s.frameStats ? s.frameStats() : null,
        nodes: s && s.graph && s.graph.graphData ? s.graph.graphData().nodes.length : null,
        links: s && s.graph && s.graph.graphData ? s.graph.graphData().links.length : null,
      })
    }
  }
  requestAnimationFrame(tick)
})`)
console.log(JSON.stringify(stats))

if (args.shot) {
  const shot = await c.send('Page.captureScreenshot', {
    format: 'png',
    clip: { x: 0, y: 0, width: 1600, height: 913, scale: Number(args.scale || 1) },
  })
  mkdirSync(dirname(args.shot), { recursive: true })
  writeFileSync(args.shot, Buffer.from(shot.data, 'base64'))
  console.log(`screenshot: ${args.shot}`)
}
const errors = c.events
  .filter((e) => e.method === 'Log.entryAdded' && e.params.entry.level === 'error')
  .map((e) => e.params.entry.text)
const exceptions = c.events
  .filter((e) => e.method === 'Runtime.exceptionThrown')
  .map((e) => e.params.exceptionDetails.exception?.description || e.params.exceptionDetails.text)
if (errors.length || exceptions.length)
  console.log('console errors:', JSON.stringify([...errors, ...exceptions].slice(0, 10)))
if (args.close) await c.send('Browser.close').catch(() => {})
c.close()
