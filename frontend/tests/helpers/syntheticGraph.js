/** A deterministic GET /api/graph payload of any size, for mapping and performance tests. */
export function syntheticGraph({
  nodes = 700,
  edges = 3000,
  diaryDays = 0,
  maps = 12,
  seed = 7,
} = {}) {
  let s = seed >>> 0
  const rand = () => {
    s = (s * 1664525 + 1013904223) >>> 0
    return s / 2 ** 32
  }
  const types = [
    'person',
    'place',
    'project',
    'thing',
    'technology',
    'organisation',
    'event',
    'topic',
  ]
  const mapNames = Array.from({ length: maps }, (_, i) => `Map ${i + 1}`)
  const out = { scope: 'default', include_diary: diaryDays > 0, nodes: [], edges: [] }
  for (const name of mapNames) {
    out.nodes.push({
      id: `maps/${name}.md`,
      title: name,
      type: 'map',
      maps: [],
      status: null,
      size_words: 60,
      degree: 0,
      summary_short: `Hub for ${name}.`,
      updated: '2026-11-01',
    })
  }
  for (let i = 0; i < nodes; i++) {
    const type = types[i % types.length]
    const map = mapNames[Math.floor(rand() * maps)]
    out.nodes.push({
      id: `knowledge/${type} ${i}.md`,
      title: `${type} ${i}`,
      type,
      maps: [map],
      status: rand() < 0.8 ? 'active' : 'archived',
      size_words: Math.round(40 + Math.exp(rand() * 6.5)),
      degree: 0,
      summary_short: `Synthetic note ${i} about ${type}.`,
      updated: `2026-${String(1 + Math.floor(rand() * 11)).padStart(2, '0')}-10`,
    })
    out.edges.push({
      source: `knowledge/${type} ${i}.md`,
      target: `maps/${map}.md`,
      kind: 'category',
      weight: 1,
    })
  }
  const knowledge = out.nodes.filter((n) => n.type !== 'map')
  const seen = new Set()
  let placed = 0
  while (placed < edges - nodes && knowledge.length > 1) {
    const a = knowledge[Math.floor(rand() * knowledge.length)]
    const b = knowledge[Math.floor(Math.pow(rand(), 2) * knowledge.length)] // hubs
    if (a === b) continue
    const kind = rand() < 0.6 ? 'inline' : 'relation:related_to'
    const key = `${a.id}|${b.id}|${kind}`
    if (seen.has(key)) continue
    seen.add(key)
    out.edges.push({ source: a.id, target: b.id, kind, weight: 1 })
    placed++
  }
  for (let d = 0; d < diaryDays; d++) {
    const day = new Date(Date.UTC(2026, 10, 22) - d * 86400000).toISOString().slice(0, 10)
    const id = `03-diary/${day.slice(0, 4)}/${day.slice(5, 7)}/${day}.md`
    out.nodes.push({
      id,
      title: day,
      type: 'diary',
      maps: [],
      status: 'complete',
      size_words: 200,
      degree: 0,
      summary_short: `Diary ${day}.`,
      updated: day,
    })
    const k = 2 + Math.floor(rand() * 4)
    for (let j = 0; j < k; j++) {
      const t = knowledge[Math.floor(rand() * knowledge.length)]
      out.edges.push({ source: id, target: t.id, kind: 'inline', weight: 1 })
    }
  }
  const degree = new Map()
  for (const e of out.edges) {
    degree.set(e.source, (degree.get(e.source) || 0) + 1)
    degree.set(e.target, (degree.get(e.target) || 0) + 1)
  }
  for (const n of out.nodes) n.degree = degree.get(n.id) || 0
  return out
}
