import { Pencil, Plus, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'

import MaterialCard from '../components/MaterialCard.jsx'
import { Button, Field, IconButton, Loading, Modal, Notice, useToast } from '../components/ui.jsx'
import { api } from '../services/api.js'

const CATEGORIES = {
  Paint: { calc: 'paint', textures: { flat: 'Smooth' }, coverage: 100, coats: 2 },
  'Stone Cladding': { calc: 'area', textures: { ledgestone: 'Stacked strips', rubble: 'Random rubble' } },
  Tiles: { calc: 'tile', textures: { tile: 'Plain tile', brick: 'Brick bond' } },
  'Texture Finish': { calc: 'area', textures: { stucco: 'Rustic', groove: 'Grooved', concrete: 'Concrete' } },
  Panels: { calc: 'area', textures: { wood: 'Wood boards', louvre: 'Louvres', acp: 'Metal sheets' } },
  'Glass Railing': { calc: 'length', textures: { glass: 'Glass' } },
  'Metal Railing': { calc: 'length', textures: { metal_bars: 'Vertical bars', metal_rails: 'Horizontal rails' } },
}

function MaterialForm({ material, onClose, onSaved }) {
  const [category, setCategory] = useState(material?.category ?? 'Paint')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const cat = CATEGORIES[category]
  const unit = { paint: 'litre', tile: 'sq ft', area: 'sq ft', length: 'running ft' }[cat.calc]
  const submit = async (e) => {
    e.preventDefault()
    const f = Object.fromEntries(new FormData(e.currentTarget))
    const body = { name: f.name, description: f.description, category, calc_type: cat.calc, texture: f.texture, color: f.color }
    for (const k of ['material_rate', 'labour_rate', 'wastage_pct', 'coverage', 'coats', 'tile_width_ft', 'tile_height_ft']) if (f[k]) body[k] = Number(f[k])
    setBusy(true)
    try { onSaved(await (material ? api.updateMaterial(material.id, body) : api.createMaterial(body))) } catch (err) { setError(err.message); setBusy(false) }
  }
  const number = (name, label, value, min = 0, step = 'any') => <Field key={`${category}-${name}`} label={label}><input name={name} type="number" step={step} min={min} required defaultValue={material?.[name] ?? value} className="field w-full" /></Field>
  return (
    <Modal title={material ? 'Edit material' : 'Add your own material'} onClose={onClose} width="max-w-lg">
      <form onSubmit={submit} className="grid grid-cols-2 gap-4">
        <div className="col-span-2"><Field label="Name"><input name="name" required maxLength={80} defaultValue={material?.name} className="field w-full" /></Field></div>
        <Field label="Category"><select value={category} onChange={(e) => setCategory(e.target.value)} className="field w-full">{Object.keys(CATEGORIES).map((c) => <option key={c}>{c}</option>)}</select></Field>
        <Field label="Look"><select key={category} name="texture" defaultValue={material?.texture} className="field w-full">{Object.entries(cat.textures).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></Field>
        {number('material_rate', `Material rate, ₹ per ${unit}`)}
        {number('labour_rate', `Labour rate, ₹ per ${cat.calc === 'length' ? 'running ft' : 'sq ft'}`)}
        {cat.calc === 'paint' && [number('coverage', 'Sq ft per litre', 100, 1), number('coats', 'Coats', 2, 1, 1)]}
        {cat.calc === 'tile' && [number('tile_width_ft', 'Tile width, ft', 2, 0.1), number('tile_height_ft', 'Tile height, ft', 1, 0.1)]}
        {number('wastage_pct', 'Wastage %', cat.calc === 'length' ? 0 : 10)}
        <Field label="Colour"><input name="color" type="color" defaultValue={material?.color ?? '#d9c3a0'} className="field w-full p-1" /></Field>
        <div className="col-span-2"><Field label="Description (optional)"><input name="description" maxLength={500} defaultValue={material?.description} className="field w-full" /></Field></div>
        {error && <Notice kind="bad" className="col-span-2">{error}</Notice>}
        <Button type="submit" variant="primary" busy={busy} className="col-span-2">{material ? 'Save changes' : 'Add material'}</Button>
      </form>
    </Modal>
  )
}

export default function CataloguePage() {
  const toast = useToast()
  const [items, setItems] = useState(null)
  const [error, setError] = useState(null)
  const [category, setCategory] = useState('All')
  const [form, setForm] = useState(null)
  const [removing, setRemoving] = useState(null)
  useEffect(() => { api.materials().then(setItems).catch((e) => setError(e.message)) }, [])

  const remove = async () => {
    const m = removing
    setRemoving(null)
    try {
      await api.deleteMaterial(m.id)
      setItems((l) => l.filter((x) => x.id !== m.id))
      toast.good(`${m.name} deleted. Saved estimates keep it.`)
    } catch (e) { toast.bad(e) }
  }

  return (
    <main className="wrap pt-10 pb-20 sm:pt-14">
      <div className="flex flex-col items-center gap-6 text-center">
        <div><h1 className="display rise">Materials</h1><p className="mx-auto mt-6 max-w-[56ch] text-lg text-balance text-muted">Compare price, lifespan and care. These are sample rates for planning, not market quotes. Add your own material to use a local price.</p></div>
        <Button variant="primary" icon={Plus} onClick={() => setForm({})}>Add your own</Button>
      </div>
      <div role="group" aria-label="Filter by category" className="mt-14 mb-6 flex flex-wrap justify-center gap-1.5">
        {['All', ...Object.keys(CATEGORIES)].map((c) => <button key={c} type="button" aria-pressed={c === category} onClick={() => setCategory(c)} className={`h-9 rounded-lg border px-4 text-sm font-medium ${c === category ? 'border-brand bg-brand text-white' : 'border-edge bg-white hover:border-brand'}`}>{c}</button>)}
      </div>
      {error ? <Notice kind="bad">{error}</Notice> : !items ? <Loading /> : (
        <div className="grid items-start gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {items.filter((m) => category === 'All' || m.category === category).map((m) => (
            <MaterialCard key={m.id} large material={m} actions={m.custom && <span className="flex"><IconButton icon={Pencil} label={`Edit ${m.name}`} onClick={() => setForm({ material: m })} /><IconButton icon={Trash2} label={`Delete ${m.name}`} onClick={() => setRemoving(m)} /></span>} />
          ))}
        </div>
      )}
      {removing && (
        <Modal title={`Delete ${removing.name}?`} onClose={() => setRemoving(null)}>
          <p>You can no longer choose it for new sections. Estimates that already use it keep it.</p>
          <div className="mt-5 flex gap-2">
            <Button variant="danger" onClick={remove}>Delete material</Button>
            <Button onClick={() => setRemoving(null)}>Keep it</Button>
          </div>
        </Modal>
      )}
      {form && <MaterialForm material={form.material} onClose={() => setForm(null)} onSaved={(m) => { setItems((l) => (form.material ? l.map((x) => (x.id === m.id ? m : x)) : [...l, m])); setForm(null) }} />}
    </main>
  )
}
