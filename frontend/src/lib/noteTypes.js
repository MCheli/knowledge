/**
 * One shared palette for note types: used by chips, badges, the heat map legend and later the
 * 3D graph. Colours are the brief's assignments (person red, place green, ...).
 */
export const NOTE_TYPE_COLORS = {
  person: '#e5484d',
  place: '#30a46c',
  project: '#f76b15',
  technology: '#3e8bff',
  organisation: '#8e4ec6',
  organization: '#8e4ec6',
  event: '#e93d82',
  topic: '#12a594',
  hobby: '#12a594',
  thing: '#ad7f58',
  map: '#f5d90a',
  diary: '#8b8d98',
  summary: '#8b8d98',
  about: '#9c6b3f',
  system: '#9c6b3f',
  note: '#6e7a8a',
  template: '#6e7a8a',
}

export const DEFAULT_TYPE_COLOR = '#6e7a8a'

/** Folder-derived types: 01-about-me and 02-systems are brown, diary is grey. */
export const FOLDER_TYPES = {
  '01-about-me': 'about',
  '02-systems': 'system',
  '03-diary': 'diary',
  maps: 'map',
  templates: 'template',
}

export function typeColor(type) {
  if (!type) return DEFAULT_TYPE_COLOR
  return NOTE_TYPE_COLORS[String(type).toLowerCase()] || DEFAULT_TYPE_COLOR
}

/** Effective type: front-matter type, else what the folder implies. */
export function effectiveType(note) {
  if (!note) return 'note'
  if (note.type) return note.type
  const folder = (note.path || '').split('/')[0]
  return FOLDER_TYPES[folder] || 'note'
}

export function typeLabel(type) {
  if (!type) return 'Note'
  const t = String(type)
  return t.charAt(0).toUpperCase() + t.slice(1)
}

/** Readable text colour (black/white) on a type colour background. */
export function onTypeColor(hex) {
  const c = (hex || DEFAULT_TYPE_COLOR).replace('#', '')
  const r = parseInt(c.slice(0, 2), 16)
  const g = parseInt(c.slice(2, 4), 16)
  const b = parseInt(c.slice(4, 6), 16)
  const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255
  return luminance > 0.62 ? '#15171c' : '#ffffff'
}
