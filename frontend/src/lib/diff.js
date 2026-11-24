/**
 * Line diff for the merge view: `theirs` (the file as it is now) against `mine` (the editor).
 * Returns [{ kind: 'same' | 'del' | 'add', text }] in order. Longest-common-subsequence on
 * lines, which is plenty for notes; very large inputs fall back to a whole-file replace.
 */
const MAX_CELLS = 4_000_000

export function diffLines(theirs, mine) {
  const a = splitLines(theirs)
  const b = splitLines(mine)
  if (a.length * b.length > MAX_CELLS) {
    return [
      ...a.map((text) => ({ kind: 'del', text })),
      ...b.map((text) => ({ kind: 'add', text })),
    ]
  }
  // Trim the common prefix and suffix first; most edits touch a few lines.
  let start = 0
  while (start < a.length && start < b.length && a[start] === b[start]) start++
  let endA = a.length
  let endB = b.length
  while (endA > start && endB > start && a[endA - 1] === b[endB - 1]) {
    endA--
    endB--
  }
  const out = a.slice(0, start).map((text) => ({ kind: 'same', text }))
  out.push(...lcsDiff(a.slice(start, endA), b.slice(start, endB)))
  out.push(...a.slice(endA).map((text) => ({ kind: 'same', text })))
  return out
}

function splitLines(text) {
  if (!text) return []
  const lines = String(text).replace(/\r\n/g, '\n').split('\n')
  if (lines[lines.length - 1] === '') lines.pop()
  return lines
}

function lcsDiff(a, b) {
  const n = a.length
  const m = b.length
  if (!n) return b.map((text) => ({ kind: 'add', text }))
  if (!m) return a.map((text) => ({ kind: 'del', text }))
  // dp[i][j] = LCS length of a[i:], b[j:]
  const width = m + 1
  const dp = new Uint32Array((n + 1) * width)
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      dp[i * width + j] =
        a[i] === b[j]
          ? dp[(i + 1) * width + j + 1] + 1
          : Math.max(dp[(i + 1) * width + j], dp[i * width + j + 1])
    }
  }
  const out = []
  let i = 0
  let j = 0
  while (i < n && j < m) {
    if (a[i] === b[j]) {
      out.push({ kind: 'same', text: a[i] })
      i++
      j++
    } else if (dp[(i + 1) * width + j] >= dp[i * width + j + 1]) {
      out.push({ kind: 'del', text: a[i] })
      i++
    } else {
      out.push({ kind: 'add', text: b[j] })
      j++
    }
  }
  while (i < n) out.push({ kind: 'del', text: a[i++] })
  while (j < m) out.push({ kind: 'add', text: b[j++] })
  return out
}

/** Counts for a summary line: how many lines differ. */
export function diffStats(ops) {
  let added = 0
  let removed = 0
  for (const op of ops) {
    if (op.kind === 'add') added++
    else if (op.kind === 'del') removed++
  }
  return { added, removed, changed: added + removed > 0 }
}
