import { useEffect, useState } from 'react'

import { api } from './api.js'
import { inr, num } from './format.js'

/** How the amount to buy is worked out, in one line. */
export function coverageText(m) {
  if (m.calc_type === 'paint') return `${num(m.coverage)} sq ft per litre, ${m.coats} coats`
  if (m.calc_type === 'tile') return `${num(m.tile_width_ft * m.tile_height_ft)} sq ft per tile`
  return m.calc_type === 'length' ? 'Sold by running ft' : 'Sold by sq ft'
}
export const rateText = (m) => `${inr(m.material_rate)} per ${m.rate_unit}`

const SHORT = {
  'paint-weatherproof': 'Weatherproof paint', 'paint-elastomeric': 'Waterproof paint', 'stone-ledge': 'Sandstone ledge', 'stone-slate': 'Grey slate', 'stone-rubble': 'Rubble stone',
  'tile-stone-look': 'Stone-look tile', 'tile-large': 'Large tile', 'tile-brick': 'Brick tile', 'texture-rustic': 'Rustic texture', 'texture-groove': 'Vertical groove',
  'texture-concrete': 'Concrete finish', 'panel-wood': 'Wood-grain panel', 'panel-louvre': 'Fluted louvre', 'panel-acp': 'Aluminium panel', 'railing-glass': 'Glass railing',
  'railing-metal': 'Painted steel', 'railing-steel': 'Stainless steel',
}
/** Under a small picture. Full names are in the catalogue and in the estimate. */
export const shortName = (m) => SHORT[m.id] ?? m.name

/** Railings are bought by length, everything else by area, so the two never mix. */
export const fits = (material, type) => (material.calc_type === 'length') === (type === 'railing')

export function useMaterials() {
  const [state, setState] = useState({ list: null, error: null })
  useEffect(() => {
    let live = true
    api.materials().then((list) => live && setState({ list, error: null })).catch((e) => live && setState({ list: null, error: e.message }))
    return () => { live = false }
  }, [])
  return { ...state, setList: (list) => setState({ list, error: null }) }
}
