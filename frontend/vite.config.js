import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import path from 'node:path'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'

// public/theme-init.js keeps its name (Vite copies public/ as is), and Cloudflare tells browsers
// to keep .js files for 4 hours. Naming it by its content hash in index.html means new HTML never
// runs an old copy.
function stampThemeInit() {
  return {
    name: 'stamp-theme-init',
    apply: 'build',
    transformIndexHtml(html) {
      const file = path.resolve(import.meta.dirname, 'public/theme-init.js')
      const hash = createHash('sha256').update(readFileSync(file)).digest('hex').slice(0, 10)
      return html.replace('src="/theme-init.js"', `src="/theme-init.js?v=${hash}"`)
    },
  }
}

export default defineConfig({
  plugins: [vue(), stampThemeInit()],
  resolve: {
    alias: [{ find: '@', replacement: path.resolve(import.meta.dirname, './src') }],
  },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: process.env.VITE_API_TARGET || 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
  test: {
    environment: 'jsdom',
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    sourcemap: false,
    // three.js lands in one lazy chunk (~1.4 MB) that only /drift and /ambient import;
    // scripts/check-bundle.mjs enforces that the reader entry never preloads it.
    chunkSizeWarningLimit: 1600,
  },
})
