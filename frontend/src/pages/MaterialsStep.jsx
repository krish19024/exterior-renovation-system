import { X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import DesignTabs from '../components/DesignTabs.jsx'
import MaterialCard from '../components/MaterialCard.jsx'
import PhotoCanvas from '../components/PhotoCanvas.jsx'
import { Button, Loading, Notice } from '../components/ui.jsx'
import { api } from '../services/api.js'
import { isOpening, REGION_STYLE } from '../services/format.js'

/** Saves once, when the picker closes. React's own onChange fires on every step while dragging. */
function ColorPicker({ value, onPick }) {
  const ref = useRef(null)
  useEffect(() => {
    const el = ref.current
    const done = () => el.value !== value && onPick(el.value)
    el.addEventListener('change', done)
    return () => el.removeEventListener('change', done)
  })
  return <input ref={ref} type="color" defaultValue={value} className="h-6 w-8 border-0 bg-transparent p-0" />
}

export default function MaterialsStep({ project, act }) {
  const [materials, setMaterials] = useState(null)
  const [error, setError] = useState(null)
  const [category, setCategory] = useState('All')
  const surfaces = project.regions.filter((r) => !isOpening(r.type))
  const design = project.designs.find((d) => d.id === project.active_design_id)
  const given = Object.fromEntries(design.assignments.map((a) => [a.region_id, a]))
  const [selected, setSelected] = useState(() => {
    const first = surfaces.find((r) => !given[r.id]) ?? surfaces[0]
    return first ? [first.id] : []
  })

  useEffect(() => { api.materials().then(setMaterials).catch((e) => setError(e.message)) }, [])

  const chosen = surfaces.filter((r) => selected.includes(r.id))
  const type = chosen[0]?.type
  const railing = type === 'railing'
  const current = given[chosen[0]?.id]
  const currentMaterial = materials?.find((m) => m.id === current?.material_id)

  const select = (id, add) => {
    const r = surfaces.find((x) => x.id === id)
    if (!r) return
    // Railings and walls take different materials, so they cannot be selected together
    const mix = chosen.length && (r.type === 'railing') !== railing
    setSelected((list) => (add && !mix ? (list.includes(id) ? list.filter((x) => x !== id) : [...list, id]) : [id]))
    if ((r.type === 'railing') !== railing) setCategory('All')
  }
  const apply = (material_id, color) => act(() => api.assign(project.id, { design_id: design.id, region_ids: selected, material_id, color }))

  if (error) return <Notice kind="bad">{error}</Notice>
  if (!materials) return <Loading>Loading materials</Loading>

  const fitting = materials.filter((m) => (m.calc_type === 'length') === railing)
  const categories = ['All', ...new Set(fitting.map((m) => m.category))]
  const suits = (m) => m.suitable_for.includes(type)
  const list = fitting.filter((m) => category === 'All' || m.category === category).sort((a, b) => suits(b) - suits(a))
  const similar = surfaces.filter((r) => r.type === type)

  return (
    <div className="space-y-4">
      <DesignTabs project={project} act={act} />
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_420px]">
        <section className="min-w-0 lg:sticky lg:top-4">
          <PhotoCanvas
            image={project.image} regions={surfaces.map((r) => ({ ...r, confirmed: true }))} selected={selected}
            onSelect={select} fillFor={(r) => given[r.id]?.color} label="Photo. Choose a section to give it a material"
          />
          <p className="mt-2 text-sm text-muted">Colours here only show your choices. The next step renders the real look. Shift-click to select several sections.</p>
          <ul className="mt-3 grid gap-2 sm:grid-cols-2">
            {surfaces.map((r) => {
              const a = given[r.id]
              const on = selected.includes(r.id)
              return (
                <li key={r.id} className={`flex items-center rounded-lg border bg-white ${on ? 'border-brand ring-1 ring-brand' : 'border-line'}`}>
                  <button type="button" aria-pressed={on} onClick={(e) => select(r.id, e.shiftKey || e.ctrlKey)} className="flex min-w-0 flex-1 items-center gap-3 px-3 py-2 text-left">
                    <span className="size-8 shrink-0 rounded border border-ink/20" style={{ background: a?.color ?? 'repeating-linear-gradient(45deg,#fff 0 4px,#dfe5e3 4px 8px)' }} />
                    <span className="min-w-0">
                      <span className="block truncate font-medium">{r.name}</span>
                      <span className="block truncate text-sm text-muted">{a?.material_name ?? 'No material yet'}</span>
                    </span>
                  </button>
                  {a && <button type="button" aria-label={`Remove material from ${r.name}`} title="Remove material" className="mr-1 flex size-9 items-center justify-center rounded-md text-muted hover:bg-bad-soft hover:text-bad" onClick={() => act(() => api.removeAssignment(project.id, a.id))}><X size={16} aria-hidden /></button>}
                </li>
              )
            })}
          </ul>
        </section>

        <section aria-label="Material catalogue" className="min-w-0">
          <h2 className="text-xl">{chosen.length > 1 ? `Material for ${chosen.length} sections` : chosen.length ? `Material for ${chosen[0].name.toLowerCase()}` : 'Choose a section first'}</h2>
          {similar.length > 1 && similar.some((r) => !selected.includes(r.id)) && (
            <Button size="sm" variant="ghost" className="mt-1 -ml-3" onClick={() => setSelected(similar.map((r) => r.id))}>Select all {similar.length} of type {REGION_STYLE[type].label.toLowerCase()}</Button>
          )}
          {current && currentMaterial && (
            <div className="panel mt-3 p-3">
              <p className="mb-2 text-sm font-medium">Colour of {current.material_name.toLowerCase()}</p>
              <div className="flex flex-wrap items-center gap-2">
                {currentMaterial.palette.map((c) => (
                  <button key={c} type="button" aria-label={`Colour ${c}`} aria-pressed={c === current.color} onClick={() => apply(current.material_id, c)} className={`size-9 rounded-md border border-ink/25 ${c === current.color ? 'ring-2 ring-brand ring-offset-2' : ''}`} style={{ background: c }} />
                ))}
                <label className="flex h-9 items-center gap-2 rounded-md border border-[#aeb9b6] px-2 text-sm font-medium">
                  Custom
                  <ColorPicker key={current.color} value={current.color} onPick={(c) => apply(current.material_id, c)} />
                </label>
              </div>
            </div>
          )}
          <div role="group" aria-label="Filter by category" className="my-3 flex flex-wrap gap-1.5">
            {categories.map((c) => <button key={c} type="button" aria-pressed={c === category} onClick={() => setCategory(c)} className={`h-8 rounded-full border px-3 text-sm font-medium ${c === category ? 'border-brand bg-brand text-white' : 'border-[#aeb9b6] bg-white hover:border-brand'}`}>{c}</button>)}
          </div>
          <div className="grid gap-3 lg:max-h-[72vh] lg:overflow-y-auto lg:p-0.5 lg:pr-2">
            {list.map((m) => <MaterialCard key={m.id} material={m} recommended={suits(m)} selected={chosen.length > 0 && chosen.every((r) => given[r.id]?.material_id === m.id)} onSelect={chosen.length ? () => apply(m.id) : undefined} />)}
          </div>
          <p className="mt-3 text-sm text-muted">Prices are sample rates for demonstration, not market quotes. You can change every rate in the estimate.</p>
        </section>
      </div>
    </div>
  )
}
