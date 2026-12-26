const inrFormat = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2, minimumFractionDigits: 0 })
const numFormat = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 })
const dateFormat = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })

/** To the paisa, for worked sums. */
export const exact = (v) => {
  // Show paise only when there are any, always as two digits
  const text = inrFormat.format(v)
  return /\.\d$/.test(text) ? `${text}0` : text
}
/** Whole rupees, for everything else on screen. */
export const inr = (v) => inrFormat.format(Math.round(v ?? 0))
export const num = (v) => numFormat.format(v ?? 0)
/** The API sends UTC without a zone marker. */
export const date = (iso) => dateFormat.format(new Date(`${iso}Z`))
export const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`

export const isOpening = (type) => type === 'window' || type === 'door'

/** What people call the parts of a house, in the order the app lists them. */
export const PARTS = {
  main_wall: ['Wall', 'Walls'],
  parapet: ['Upper wall', 'Upper walls'],
  balcony: ['Balcony', 'Balconies'],
  railing: ['Railing', 'Railings'],
  pillar: ['Pillar', 'Pillars'],
  roof_edge: ['Roof edge', 'Roof edges'],
  gate: ['Gate', 'Gates'],
  window: ['Window', 'Windows'],
  door: ['Door', 'Doors'],
}
export const partName = (type, count = 1) => PARTS[type][count === 1 ? 0 : 1]

/** Where an outline came from. */
export const SOURCES = { ai: 'Suggested by AI', ai_click: 'Magic select', corrected: 'AI, corrected by you', manual: 'Drawn by you' }

/** Surfaces that can take a material, grouped by kind. */
export const groupsOf = (regions) => Object.keys(PARTS)
  .filter((type) => !isOpening(type))
  .map((type) => ({ type, regions: regions.filter((r) => r.type === type) }))
  .filter((g) => g.regions.length)

export const STEPS = [
  { key: 'photo', label: 'Photo' },
  { key: 'sections', label: 'Sections' },
  { key: 'design', label: 'Design' },
  { key: 'cost', label: 'Cost' },
  { key: 'report', label: 'Report' },
]
/** Where a project continues, from the status the server reports. Also catches addresses of older versions. */
export const STEP_OF = { photo: 'photo', regions: 'sections', materials: 'design', preview: 'design', estimate: 'cost', report: 'report' }
