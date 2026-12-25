import { Pencil, Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'

import SiteHeader from '../components/SiteHeader.jsx'
import { Button, Field, Modal, Notice, useToast } from '../components/ui.jsx'
import { api } from '../services/api.js'
import { inr } from '../services/format.js'
import { coverageText, rateText, useMaterials } from '../services/materials.js'

const CATEGORIES = {
  Paint: { short: 'Paint', calc: 'paint', textures: { flat: 'Smooth' } },
  'Stone Cladding': { short: 'Stone', calc: 'area', textures: { ledgestone: 'Stacked strips', rubble: 'Random rubble' } },
  Tiles: { short: 'Tiles', calc: 'tile', textures: { tile: 'Plain tile', brick: 'Brick bond' } },
  'Texture Finish': { short: 'Texture', calc: 'area', textures: { stucco: 'Rustic', groove: 'Grooved', concrete: 'Concrete' } },
  Panels: { short: 'Panels', calc: 'area', textures: { wood: 'Wood boards', louvre: 'Louvres', acp: 'Metal sheets' } },
  'Glass Railing': { short: 'Railings', calc: 'length', textures: { glass: 'Glass' } },
  'Metal Railing': { short: 'Railings', calc: 'length', textures: { metal_bars: 'Vertical bars', metal_rails: 'Horizontal rails' } },
}
const FILTERS = ['All', ...new Set(Object.values(CATEGORIES).map((c) => c.short))]
const UNIT = { paint: 'litre', tile: 'sq ft', area: 'sq ft', length: 'running ft' }

function MaterialForm({ material, onClose, onSaved }) {
  const [category, setCategory] = useState(material?.category ?? 'Paint')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(null)
  const { calc, textures } = CATEGORIES[category]
  const submit = async (e) => {
    e.preventDefault()
    const f = Object.fromEntries(new FormData(e.currentTarget))
    const body = { name: f.name, description: f.description, category, calc_type: calc, texture: f.texture, color: f.color }
    for (const k of ['material_rate', 'labour_rate', 'wastage_pct', 'coverage', 'coats', 'tile_width_ft', 'tile_height_ft']) if (f[k]) body[k] = Number(f[k])
    setBusy('Saving')
    try { onSaved(await (material ? api.updateMaterial(material.id, body) : api.createMaterial(body))) } catch (err) { setError(err.message); setBusy(null) }
  }
  const number = (name, label, value, min = 0, step = 'any') => (
    <Field key={`${category}-${name}`} label={label}>{(id) => <input id={id} name={name} type="number" inputMode="decimal" step={step} min={min} required defaultValue={material?.[name] ?? value} className="field nums" />}</Field>
  )
  return (
    <Modal title={material ? 'Change this material' : 'Add your own material'} onClose={onClose}>
      <form onSubmit={submit} className="grid grid-cols-2 gap-4">
        <div className="col-span-2"><Field label="Name">{(id) => <input id={id} name="name" required maxLength={80} autoFocus defaultValue={material?.name} placeholder="Local red sandstone" className="field" />}</Field></div>
        <Field label="Kind">{(id) => <select id={id} value={category} onChange={(e) => setCategory(e.target.value)} className="field">{Object.keys(CATEGORIES).map((c) => <option key={c}>{c}</option>)}</select>}</Field>
        <Field label="Look">{(id) => <select id={id} key={category} name="texture" defaultValue={material?.texture} className="field">{Object.entries(textures).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>}</Field>
        {number('material_rate', `Material, ₹/${UNIT[calc]}`)}
        {number('labour_rate', `Labour, ₹/${calc === 'length' ? 'running ft' : 'sq ft'}`)}
        {calc === 'paint' && [number('coverage', 'Sq ft per litre', 100, 1), number('coats', 'Coats', 2, 1, 1)]}
        {calc === 'tile' && [number('tile_width_ft', 'Tile width, ft', 2, 0.1), number('tile_height_ft', 'Tile height, ft', 1, 0.1)]}
        {number('wastage_pct', 'Wastage, %', calc === 'length' ? 0 : 10)}
        <Field label="Colour">{(id) => <input id={id} name="color" type="color" defaultValue={material?.color ?? '#d9c3a0'} className="field p-1" />}</Field>
        <div className="col-span-2"><Field label="Note, if you like">{(id) => <input id={id} name="description" maxLength={500} defaultValue={material?.description} className="field" />}</Field></div>
        {error && <Notice kind="bad" className="col-span-2">{error}</Notice>}
        <Button type="submit" variant="primary" busy={busy} className="col-span-2">{material ? 'Save the changes' : 'Add the material'}</Button>
      </form>
    </Modal>
  )
}

function Detail({ material: m, onClose, onEdit, onDeleted }) {
  const toast = useToast()
  const [asking, setAsking] = useState(false)
  const remove = async () => {
    try {
      await api.deleteMaterial(m.id)
      toast.say(`${m.name} was deleted. Saved costs keep it.`)
      onDeleted()
    } catch (e) { toast.bad(e); onClose() }
  }
  const facts = [
    ['Material', rateText(m)],
    ['Labour', `${inr(m.labour_rate)} per ${m.calc_type === 'length' ? 'running ft' : 'sq ft'}`],
    ['Quantity', coverageText(m)],
    m.lifespan && ['Lasts', m.lifespan], m.maintenance && ['Care', m.maintenance], m.advice && ['Good to know', m.advice],
  ].filter(Boolean)
  return (
    <Modal title={m.name} onClose={onClose}>
      <img src={m.texture_url} alt={`${m.name}, close up`} className="aspect-16/9 w-full rounded-[10px] object-cover" />
      {m.description && <p className="mt-4">{m.description}</p>}
      <dl className="nums mt-4 divide-y divide-line border-t border-line text-[15px]">
        {facts.map(([k, v]) => <div key={k} className="grid grid-cols-[6.5rem_1fr] gap-3 py-2.5"><dt className="text-muted">{k}</dt><dd>{v}</dd></div>)}
      </dl>
      {m.custom && (asking ? (
        <div className="mt-4 flex flex-wrap items-center gap-2"><p className="w-full text-[15px]">Costs that already use it keep it.</p><Button className="border-bad text-bad hover:border-bad hover:bg-bad-soft" onClick={remove}>Delete the material</Button><Button variant="quiet" onClick={() => setAsking(false)}>Keep it</Button></div>
      ) : (
        <div className="mt-4 flex gap-2"><Button icon={Pencil} onClick={onEdit}>Change</Button><Button variant="danger" onClick={() => setAsking(true)}><Trash2 size={18} strokeWidth={1.8} aria-hidden />Delete</Button></div>
      ))}
    </Modal>
  )
}

export default function Materials() {
  const { list, error, setList } = useMaterials()
  const [filter, setFilter] = useState('All')
  const [open, setOpen] = useState(null)
  const [form, setForm] = useState(null) // { material? }
  const shown = list?.filter((m) => filter === 'All' || CATEGORIES[m.category]?.short === filter)

  return (
    <div className="min-h-dvh">
      <SiteHeader />
      <main>
        <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-3 px-4 pt-2 pb-5 sm:px-6">
          <div>
            <h1 className="text-[2.125rem] tracking-[-0.04em] sm:text-4xl">{list ? `${list.length} materials, side by side` : 'Materials, side by side'}</h1>
            <p className="mt-1.5 text-muted">Sample rates for planning. Open one for lifespan and care.</p>
          </div>
          <div className="flex min-w-0 flex-wrap items-center gap-x-6 gap-y-2">
            <div role="radiogroup" aria-label="Kind of material" className="no-bar -mx-4 flex gap-5.5 overflow-x-auto px-4 sm:mx-0 sm:px-0">
              {FILTERS.map((f) => <button key={f} type="button" role="radio" aria-checked={f === filter} onClick={() => setFilter(f)} className="h-11 shrink-0 border-y-3 border-transparent hover:underline aria-checked:border-b-ink aria-checked:font-semibold aria-checked:no-underline">{f}</button>)}
            </div>
            <Button icon={Plus} onClick={() => setForm({})}>Add your own</Button>
          </div>
        </div>
        {error ? <Notice kind="bad" className="mx-6">{error}</Notice> : (
          <ul className="grid grid-cols-2 gap-[3px] sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6">
            {!shown && Array.from({ length: 18 }, (_, i) => <li key={i} className="skeleton aspect-[24/25] rounded-none" />)}
            {shown?.map((m) => (
              <li key={m.id}>
                <button type="button" onClick={() => setOpen(m)} className="group relative block aspect-[24/25] w-full overflow-hidden text-left focus-visible:-outline-offset-4">
                  <img src={m.texture_url} alt="" loading="lazy" className="absolute inset-0 size-full object-cover" />
                  <span className="absolute bottom-0 left-0 max-w-[92%] rounded-tr-[10px] bg-white px-3 pt-2 pb-2 transition-[padding] duration-200 ease-out group-hover:pr-5 group-hover:pb-3.5">
                    <span className="block text-sm leading-snug font-semibold sm:truncate">{m.name}</span>
                    <span className="nums block truncate text-sm">{rateText(m)}{m.custom && ', yours'}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </main>
      {open && <Detail material={open} onClose={() => setOpen(null)} onEdit={() => { setForm({ material: open }); setOpen(null) }} onDeleted={() => { setList(list.filter((x) => x.id !== open.id)); setOpen(null) }} />}
      {form && <MaterialForm material={form.material} onClose={() => setForm(null)} onSaved={(m) => { setList(form.material ? list.map((x) => (x.id === m.id ? m : x)) : [...list, m]); setForm(null) }} />}
    </div>
  )
}
