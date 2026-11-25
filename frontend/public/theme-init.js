// Apply the saved theme before first paint to avoid a light flash on dark-mode devices.
// A same-origin file rather than an inline script: the CSP (script-src 'self') blocks inline.
try {
  var t = localStorage.getItem('knowledge-theme')
  var dark =
    t === 'dark' || (t !== 'light' && window.matchMedia('(prefers-color-scheme: dark)').matches)
  if (dark) document.documentElement.classList.add('dark')
} catch (e) {
  /* storage unavailable */
}
