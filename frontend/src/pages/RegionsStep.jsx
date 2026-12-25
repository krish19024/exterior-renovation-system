import { MousePointer2, PenTool, Sparkles, Square, Trash2, Undo2, WandSparkles } from 'lucide-react'
import { useEffect, useState } from 'react'

import { useApp } from '../App.jsx'
import PhotoCanvas from '../components/PhotoCanvas.jsx'
import { Badge, Button, IconButton, Notice, useToast } from '../components/ui.jsx'
import { api } from '../services/api.js'
import { REGION_STYLE, SOURCE_LABEL } from '../services/format.js'

const TOOLS = [
  { key: 'select', label: 'Select', icon: MousePointer2, help: 'Click a section to edit it. Drag white points to move them. Click a small dark point to add one, double-click a point to remove it.' },
  { key: 'magic', label: 'Magic select', icon: WandSparkles, help: 'Click once on a wall, pillar or railing. AI finds its edges. Click again to add a missed part, or Shift-click to remove one.' },
  { key: 'draw', label: 'Draw', icon: PenTool, help: 'Click around the edge, point by point. Click the first point to finish.' },
  { key: 'rect', label: 'Box', icon: Square, help: 'Drag a box. Good for windows and doors.' },
]

function TypeSelect({ value, onChange, ...rest }) {
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)} className="field w-full" {...rest}>
      {Object.entries(REGION_STYLE).map(([k, s]) => <option key={k} value={k}>{s.label}</option>)}
    </select>
  )
}

/** Undo a deletion: the outline, its typed sizes, and its material and rates in every design. */
async function restore(project, r) {
  const added = await api.addRegions(project.id, [{ type: r.type, polygon: r.polygon, name: r.name, source: r.source, confidence: r.confidence }])
  const region_id = added.regions.at(-1).id
  if (r.confirmed) await api.updateRegion(project.id, region_id, { confirmed: true })
  if (Object.keys(r.measurement).length) await api.saveMeasurements(project.id, { regions: [{ region_id, ...r.measurement }] })
  for (const design of project.designs) {
    const a = design.assignments.find((x) => x.region_id === r.id)
    if (!a) continue
    let next
    try {
      next = await api.assign(project.id, { design_id: design.id, region_ids: [region_id], material_id: a.material_id, color: a.color })
    } catch (e) {
      if (e.status === 404) continue // the user's own material was deleted since
      throw e
    }
    if (a.rates_edited) {
      const copy = next.designs.find((d) => d.id === design.id).assignments.find((x) => x.region_id === region_id)
      const { material_rate, labour_rate, coverage, coats, wastage_pct, tile_width_ft, tile_height_ft } = a
      await api.updateAssignment(project.id, copy.id, { material_rate, labour_rate, coverage, coats, wastage_pct, tile_width_ft, tile_height_ft })
    }
  }
  return api.project(project.id)
}

export default function RegionsStep({ project, act }) {
  const { caps } = useApp()
  const toast = useToast()
  const [tool, setTool] = useState('select')
  const [selected, setSelected] = useState(null)
  const [draft, setDraft] = useState([])
  const [closed, setClosed] = useState(false)
  const [clicks, setClicks] = useState([]) // magic select: { at, label }
  const [type, setType] = useState('main_wall')
  const [busy, setBusy] = useState(null)
  const [notes, setNotes] = useState([])
  const region = project.regions.find((r) => r.id === selected)
  const ai = caps.ai_segmentation

  const reset = () => { setDraft([]); setClosed(false); setClicks([]) }
  const pickTool = (key) => { reset(); setTool(key); if (key !== 'select') setSelected(null) }

  const detect = async () => {
    setBusy('Finding walls, windows and doors')
    pickTool('select')
    const p = await act(() => api.detectRegions(project.id))
    if (p) setNotes(p.notes)
    setBusy(null)
  }

  const magic = async (at, evt) => {
    const next = [...clicks, { at, label: evt.shiftKey && clicks.length ? 0 : 1 }]
    setBusy('Finding the edges')
    try {
      const r = await api.segmentPoint(project.id, next.map((c) => c.at), next.map((c) => c.label))
      setDraft(r.polygon)
      setClicks(next)
      setClosed(true)
    } catch (e) { toast.bad(e) }
    setBusy(null)
  }

  const save = async () => {
    const p = await act(() => api.addRegions(project.id, [{ type, polygon: draft, source: tool === 'magic' ? 'ai_click' : 'manual' }]))
    if (p) reset()
  }

  const remove = async (r) => {
    setSelected(null)
    const p = await act(() => api.deleteRegion(project.id, r.id))
    if (p) {
      toast.good(`${r.name} removed.`, {
        label: 'Undo',
        run: () => act(() => restore(project, r)),
      })
    }
  }

  useEffect(() => {
    const onKey = (e) => {
      if (e.target.closest?.('input, select, textarea, dialog')) return
      if (e.key === 'Escape') { setDraft([]); setClosed(false); setClicks([]) }
      if (e.key === 'Enter' && tool === 'draw' && draft.length >= 3 && !closed) { e.preventDefault(); setClosed(true) }
      if (e.key === 'Backspace' && tool === 'draw' && !closed) setDraft((d) => d.slice(0, -1))
      if (e.key === 'Delete' && region) remove(region)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
      <section className="min-w-0">
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <div role="group" aria-label="Tools" className="flex rounded-lg border border-line bg-white p-1">
            {TOOLS.filter((t) => ai || t.key !== 'magic').map((t) => (
              <button key={t.key} type="button" aria-pressed={tool === t.key} onClick={() => pickTool(t.key)} className={`flex h-9 items-center gap-2 rounded-md px-3 text-sm font-semibold ${tool === t.key ? 'bg-brand text-white' : 'hover:bg-brand-soft'}`}>
                <t.icon size={16} aria-hidden /> <span className="max-sm:sr-only">{t.label}</span>
              </button>
            ))}
          </div>
          {ai && <Button size="sm" icon={Sparkles} busy={Boolean(busy)} onClick={detect}>{project.regions.length ? 'Detect again' : 'Find sections with AI'}</Button>}
        </div>
        <PhotoCanvas
          image={project.image} regions={project.regions} selected={selected ? [selected] : []} editable
          tool={closed ? 'done' : tool} draft={draft} busy={busy}
          onSelect={(id) => setSelected(id)}
          onPoint={(at, evt) => {
            if (tool === 'magic') magic(at, evt)
            else if (tool === 'draw' && !closed) setDraft((d) => [...d, at])
          }}
          onClose={() => setClosed(true)}
          onRect={(pts) => { setDraft(pts); setClosed(true) }}
          onPolygon={(r, polygon) => act(() => api.updateRegion(project.id, r.id, { polygon }))}
        />
        <p className="mt-2 min-h-10 text-sm text-muted">{TOOLS.find((t) => t.key === tool).help}</p>
      </section>

      <aside className="space-y-4">
        {closed ? (
          <div className="panel space-y-3 p-4">
            <h2 className="text-lg">What is this section?</h2>
            <TypeSelect value={type} onChange={setType} aria-label="Section type" />
            <div className="flex gap-2">
              <Button variant="primary" onClick={save}>Add section</Button>
              <Button onClick={reset}>Discard</Button>
            </div>
            {tool === 'magic' && <p className="text-sm text-muted">Not quite right? Click a missed part to add it, or Shift-click to remove a part.</p>}
          </div>
        ) : tool === 'draw' && draft.length > 0 ? (
          <div className="panel flex flex-wrap gap-2 p-4">
            <Button variant="primary" disabled={draft.length < 3} onClick={() => setClosed(true)}>Finish outline</Button>
            <Button icon={Undo2} onClick={() => setDraft((d) => d.slice(0, -1))}>Undo point</Button>
          </div>
        ) : region ? (
          <div className="panel space-y-3 p-4">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-lg">{region.code}  {region.name}</h2>
              <IconButton icon={Trash2} label={`Delete ${region.name}`} onClick={() => remove(region)} className="text-bad" />
            </div>
            <TypeSelect value={region.type} aria-label="Section type" onChange={(t) => act(() => api.updateRegion(project.id, region.id, { type: t }))} />
            <input
              key={`${region.id}${region.name}`} defaultValue={region.name} aria-label="Section name" maxLength={80} className="field w-full"
              onBlur={(e) => {
                const name = e.target.value.trim()
                if (name && name !== region.name) act(() => api.updateRegion(project.id, region.id, { name }))
                else e.target.value = region.name
              }}
              onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
            />
            <p className="text-sm text-muted">
              {SOURCE_LABEL[region.source]}{region.confidence != null && region.source !== 'manual' ? `, ${Math.round(region.confidence * 100)}% confidence` : ''}
            </p>
          </div>
        ) : null}

        {project.regions.length === 0 && !draft.length ? (
          <div className="space-y-3">
            <h2 className="text-3xl">Mark the parts of your house</h2>
            <p className="text-muted">Each part can get its own material. Windows and doors are marked too, so they stay as they are and are taken out of the wall area.</p>
            {ai ? <Button variant="primary" icon={Sparkles} busy={Boolean(busy)} onClick={detect}>Find sections with AI</Button> : <Notice>AI detection is off on this server. Use Draw or Box.</Notice>}
          </div>
        ) : project.regions.length > 0 && (
          <div>
            <h2 className="mb-2 text-lg">Sections ({project.regions.length})</h2>
            <ul className="panel max-h-[46vh] divide-y divide-line overflow-y-auto overflow-x-hidden">
              {project.regions.map((r) => (
                <li key={r.id}>
                  <button type="button" aria-pressed={selected === r.id} onClick={() => { pickTool('select'); setSelected(r.id) }} className={`flex w-full items-center gap-2.5 px-3 py-2 text-left text-sm ${selected === r.id ? 'bg-brand-soft' : 'hover:bg-plaster'}`}>
                    <span className="size-3.5 shrink-0 rounded-sm border border-ink/40" style={{ background: REGION_STYLE[r.type].color }} />
                    <span className="min-w-0 flex-1 truncate font-medium">{r.name}</span>
                    <Badge tone={r.source === 'ai' && !r.confirmed ? 'warn' : 'plain'}>{r.source === 'ai' && !r.confirmed ? 'Check' : r.source === 'manual' ? 'Drawn' : r.source === 'corrected' ? 'Corrected' : 'AI'}</Badge>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        {notes.map((n) => <Notice key={n} kind="warn">{n}</Notice>)}
      </aside>
    </div>
  )
}
