const inrFormat = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2, minimumFractionDigits: 0 })
const numFormat = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 })
const dateFormat = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })

export const inr = (v) => {
  // Show paise only when there are any, always as two digits
  const text = inrFormat.format(v)
  return /\.\d$/.test(text) ? `${text}0` : text
}
export const num = (v) => numFormat.format(v ?? 0)
/** The API sends UTC without a zone marker. */
export const date = (iso) => dateFormat.format(new Date(`${iso}Z`))

export const REGION_STYLE = {
  main_wall: { label: 'Main wall', color: '#1fae73' },
  balcony: { label: 'Balcony', color: '#f5c518' },
  pillar: { label: 'Pillar / column', color: '#ff7a1a' },
  parapet: { label: 'Parapet wall', color: '#a45ee5' },
  gate: { label: 'Gate area', color: '#ee4f9b' },
  roof_edge: { label: 'Roof edge', color: '#14c3c9' },
  railing: { label: 'Railing', color: '#ffffff' },
  window: { label: 'Window', color: '#3e8bff' },
  door: { label: 'Door', color: '#f0443a' },
}
export const isOpening = (type) => type === 'window' || type === 'door'

export const SOURCE_LABEL = {
  ai: 'AI suggestion',
  ai_click: 'AI magic select',
  corrected: 'AI, corrected by you',
  manual: 'Drawn by you',
}

export const STEPS = [
  { key: 'photo', label: 'Photo' },
  { key: 'regions', label: 'Sections' },
  { key: 'materials', label: 'Materials' },
  { key: 'preview', label: 'Preview' },
  { key: 'estimate', label: 'Estimate' },
  { key: 'report', label: 'Report' },
]
