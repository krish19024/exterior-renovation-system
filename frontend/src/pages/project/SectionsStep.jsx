import { MousePointer2, Pencil, Square, Trash2, Undo2, WandSparkles } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import PhotoCanvas from '../../components/PhotoCanvas.jsx'
import { Button, Field, IconButton, Notice, useToast } from '../../components/ui.jsx'
import Workspace from '../../components/Workspace.jsx'
import { api } from '../../services/api.js'
import { groupsOf, isOpening, partName, PARTS, plural, SOURCES } from '../../services/format.js'
import { restoreSection, restoreType } from '../../services/restore.js'

const TOOLS = [
  { key: 'select', label: 'Select', icon: MousePointer2, help: 'Point at the photo to check one. Click to fix its outline.' },
  { key: 'magic', label: 'Magic select', short: 'Magic', icon: WandSparkles, help: 'Click once on a wall or window and its edges are found. Click a missed part to add it, or Shift-click to take a part out.' },
  { key: 'draw', label: 'Draw', icon: Pencil, help: 'Click around the edge, point by point. Click the first point to finish.' },
  { key: 'rect', label: 'Box', icon: Square, help: 'Drag a box from corner to corner. Good for windows and doors.' },
]

function Tools({ tools, tool, onPick, undo }) {
  const look = 'flex shrink-0 items-center justify-center rounded-lg font-medium transition-colors duration-150 max-lg:h-12.5 max-lg:min-w-0 max-lg:flex-1 max-lg:flex-col max-lg:gap-1 max-lg:text-[13px] lg:h-11 lg:gap-2.5 lg:px-4 lg:text-[15px]'
  return (
    <div role="toolbar" aria-label="Tools" className="flex gap-1 bg-white p-1.5 max-lg:border-b max-lg:border-line max-lg:px-3 lg:absolute lg:bottom-6 lg:left-1/2 lg:-translate-x-1/2 lg:rounded-xl">
      {tools.map((t) => (
        <button key={t.key} type="button" aria-pressed={tool === t.key} onClick={() => onPick(t.key)} className={`${look} ${tool === t.key ? 'bg-ink text-white' : 'hover:bg-wash'}`}>
          <t.icon size={18} strokeWidth={1.8} aria-hidden />
          {t.short ? <><span className="lg:hidden">{t.short}</span><span className="max-lg:hidden">{t.label}</span></> : t.label}
        </button>
      ))}
      <button type="button" disabled={!undo} onClick={undo ?? undefined} className={`${look} hover:bg-wash disabled:bg-transparent disabled:text-[#8d8d8d]`}>
        <Undo2 size={18} strokeWidth={1.8} aria-hidden />Undo
      </button>
    </div>
  )
}

function TypeSelect({ id, value, onChange }) {
  return (
    <select id={id} value={value} onChange={(e) => onChange(e.target.value)} className="field">
      {Object.entries(PARTS).map(([key, [one]]) => <option key={key} value={key}>{one}</option>)}
    </select>
  )
}

export default function SectionsStep({ project, act, go, finding, findSections }) {
  const toast = useToast()
  const { image, regions } = project
  const groups = groupsOf(regions)
  const openings = regions.filter((r) => isOpening(r.type))
  const [tool, setTool] = useState('select')
  const [selected, setSelected] = useState(null)
  const [kind, setKind] = useState('main_wall') // the group shown in yellow
  const [draft, setDraft] = useState([])
  const [closed, setClosed] = useState(false)
  const [clicks, setClicks] = useState([]) // magic select: { at, label }
  const [type, setType] = useState('main_wall') // of the next section
  const [busy, setBusy] = useState(null)
  const [history, setHistory] = useState([]) // steps that undo what was done, newest last
  const working = useRef(false)

  const region = regions.find((r) => r.id === selected)
  const shown = groups.some((g) => g.type === kind) || kind === 'openings' ? kind : groups[0]?.type
  const lit = regions.filter((r) => (shown === 'openings' ? isOpening(r.type) : r.type === shown)).map((r) => r.id)
  const tools = TOOLS.filter((t) => findSections || t.key !== 'magic')
  const drawing = draft.length > 0

  const reset = () => { setDraft([]); setClosed(false); setClicks([]) }
  const pickTool = (key) => { reset(); setTool(key); setSelected(null) }
  const remember = (step) => setHistory((h) => [...h.slice(-29), step])

  /** Run a change and keep the step that takes it back. */
  const change = async (run, back) => {
    const done = await act(run)
    if (done) remember(back(done))
    return done
  }
  const update = (r, body, old) => change(() => api.updateRegion(project.id, r.id, body), () => () => api.updateRegion(project.id, r.id, old))
  const changeType = (r, to) => {
    const before = project
    return change(() => api.updateRegion(project.id, r.id, { type: to }), () => () => restoreType(before, r))
  }

  const undo = async () => {
    if (working.current) return
    working.current = true
    const step = history.at(-1)
    setSelected(null)
    if (await act(step)) setHistory((h) => h.filter((s) => s !== step))
    working.current = false
  }

  const find = async () => {
    pickTool('select')
    setHistory([]) // the search replaces suggestions, so older steps no longer apply
    await findSections()
  }

  const magic = async (at, evt) => {
    const next = [...clicks, { at, label: evt.shiftKey && clicks.length ? 0 : 1 }]
    setBusy('Finding the edges')
    try {
      const found = await api.segmentPoint(project.id, next.map((c) => c.at), next.map((c) => c.label))
      setDraft(found.polygon)
      setClicks(next)
      setClosed(true)
    } catch (e) { toast.bad(e) }
    setBusy(null)
  }

  const add = async () => {
    const done = await change(
      () => api.addRegions(project.id, [{ type, polygon: draft, source: tool === 'magic' ? 'ai_click' : 'manual' }]),
      (p) => () => api.deleteRegion(project.id, p.regions.at(-1).id),
    )
    if (!done) return
    reset()
    setKind(isOpening(type) ? 'openings' : type)
  }

  const remove = async (r) => {
    setSelected(null)
    const before = project
    if (await change(() => api.deleteRegion(project.id, r.id), () => () => restoreSection(before, r))) toast.say(`${r.name} was removed. Undo brings it back.`)
  }

  useEffect(() => {
    const onKey = (e) => {
      if (e.target.closest?.('input, select, textarea, dialog')) return
      if (e.key === 'Escape') { if (drawing) reset(); else setSelected(null) }
      if (e.key === 'Enter' && tool === 'draw' && draft.length >= 3 && !closed) { e.preventDefault(); setClosed(true) }
      if (e.key === 'Backspace' && tool === 'draw' && !closed) setDraft((d) => d.slice(0, -1))
      if (e.key === 'Delete' && region) remove(region)
      if (e.key.toLowerCase() === 'z' && (e.ctrlKey || e.metaKey) && !drawing && history.length) { e.preventDefault(); undo() }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  const next = async () => {
    // Moving on means the outlines are right
    if (regions.every((r) => r.confirmed) || await act(() => api.confirmRegions(project.id))) go('design')
  }

  const stage = (
    <PhotoCanvas
      image={image} regions={regions} selected={selected} lit={lit} editable tool={closed ? 'done' : tool} draft={draft}
      busy={busy ?? (finding === 'busy' ? 'Finding walls, windows and doors' : null)}
      onSelect={setSelected}
      onPoint={(at, evt) => {
        if (tool === 'magic') magic(at, evt)
        else if (tool === 'draw' && !closed) setDraft((d) => [...d, at])
      }}
      onClose={() => setClosed(true)}
      onRect={(pts) => { setDraft(pts); setClosed(true) }}
      onPolygon={(r, polygon) => update(r, { polygon }, { polygon: r.polygon })}
    />
  )

  let panel
  if (closed) {
    panel = (
      <>
        <div>
          <h2>What did you mark?</h2>
          {tool === 'magic' && <p className="mt-2 text-muted">Click a missed part to add it, or Shift-click to take a part out.</p>}
        </div>
        <Field label="Part of the house">{(id) => <TypeSelect id={id} value={type} onChange={setType} />}</Field>
        <Button variant="quiet" className="-ml-3" onClick={reset}>Throw this outline away</Button>
      </>
    )
  } else if (tool === 'draw' && drawing) {
    panel = (
      <>
        <div>
          <h2>{plural(draft.length, 'point')}</h2>
          <p className="mt-2 text-muted">Click the first point to finish, or use the button below.</p>
        </div>
        <Button onClick={() => setDraft((d) => d.slice(0, -1))}>Take back the last point</Button>
      </>
    )
  } else if (region) {
    panel = (
      <>
        <div className="flex items-start justify-between gap-2">
          <h2 className="min-w-0 break-words">{region.name}</h2>
          <IconButton icon={Trash2} label={`Delete ${region.name}`} onClick={() => remove(region)} className="-mt-1.5 -mr-2 text-bad" />
        </div>
        <p className="text-muted">Drag a white point to move it. Click a small dark one to add a point, double-click to remove one.</p>
        <Field label="Part of the house">
          {(id) => <TypeSelect id={id} value={region.type} onChange={(t) => { setKind(isOpening(t) ? 'openings' : t); changeType(region, t) }} />}
        </Field>
        <Field label="Name">
          {(id) => (
            <input
              key={`${region.id}${region.name}`} id={id} defaultValue={region.name} maxLength={80} autoComplete="off" className="field"
              onBlur={(e) => {
                const name = e.target.value.trim()
                if (name && name !== region.name) update(region, { name }, { name: region.name })
                else e.target.value = region.name
              }}
              onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
            />
          )}
        </Field>
        <p className="nums text-sm text-muted">{SOURCES[region.source]}{region.confidence != null && region.source !== 'manual' ? `, ${Math.round(region.confidence * 100)}% sure` : ''}</p>
        <Button onClick={() => setSelected(null)}>Done with this one</Button>
      </>
    )
  } else if (!regions.length) {
    panel = (
      <>
        <div>
          <h2>{finding === 'busy' ? 'Looking at your house' : 'Mark the walls'}</h2>
          <p className="mt-2 text-muted">{finding === 'busy' ? 'This takes up to a minute. The outlines appear on the photo when they are ready.' : 'Each part you mark can get its own material. Windows and doors are marked too, so they stay as they are.'}</p>
        </div>
        {findSections ? finding !== 'busy' && <Button onClick={find}>Find the sections for me</Button> : <Notice>Automatic search is switched off on this server. Use Draw or Box.</Notice>}
        {finding !== 'busy' && finding?.notes.map((n) => <Notice key={n}>{n}</Notice>)}
      </>
    )
  } else {
    const row = 'flex w-full items-center justify-between gap-3 rounded-[10px] px-3 text-left transition-colors duration-150 max-lg:h-11 max-lg:w-auto max-lg:border lg:min-h-11.5'
    const pick = (key) => { setKind(key); if (tool !== 'select') pickTool('select') }
    const line = (key, label, count) => {
      const on = shown === key
      return (
        <li key={key}>
          <button type="button" aria-pressed={on} onClick={() => pick(key)} className={`${row} ${on ? 'bg-sun font-semibold max-lg:border-sun' : 'hover:bg-wash max-lg:border-edge'}`}>
            <span>{label}</span><span className={`nums ${on ? '' : 'max-lg:font-semibold'}`}>{count}</span>
          </button>
        </li>
      )
    }
    panel = (
      <>
        <div>
          <h2>{plural(regions.length, 'section')} marked</h2>
          <p className="mt-2 text-muted max-lg:hidden">{TOOLS.find((t) => t.key === tool).help}</p>
          {tool !== 'select' && <p className="mt-2 text-muted lg:hidden">{TOOLS.find((t) => t.key === tool).help}</p>}
        </div>
        <ul className="gap-2 max-lg:flex max-lg:flex-wrap lg:-mx-3 lg:space-y-0.5">
          {groups.map((g) => line(g.type, partName(g.type, g.regions.length), g.regions.length))}
          {openings.length > 0 && line('openings', 'Windows and doors', openings.length)}
        </ul>
        <div>
          <h3 className="text-base leading-snug tracking-normal">{shown === 'openings' ? 'Windows and doors' : partName(shown, 2)}, one by one</h3>
          <ul aria-label="Open one section" className="mt-1.5 divide-y divide-line border-y border-line">
            {regions.filter((r) => lit.includes(r.id)).map((r) => (
              <li key={r.id}>
                <button type="button" onClick={() => { pickTool('select'); setSelected(r.id) }} className="group flex min-h-11 w-full items-center justify-between gap-3 py-2 text-left text-[15px]">
                  <span className="min-w-0 truncate group-hover:underline">{r.name}</span>
                  <span className="shrink-0 text-sm text-muted">{r.source === 'ai' && !r.confirmed ? 'Check this one' : SOURCES[r.source]}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
        {finding !== 'busy' && finding?.notes.map((n) => <Notice key={n}>{n}</Notice>)}
        {openings.length > 0 && <p className="text-sm text-muted">Windows and doors stay as they are. Their area is taken off the walls.</p>}
        {!groups.length && <Notice>Mark at least one wall to go on. Magic select does it with one click.</Notice>}
        {findSections && <Button className="w-full" disabled={finding === 'busy'} onClick={find}>Find sections again</Button>}
      </>
    )
  }

  const action = closed ? <Button variant="primary" onClick={add}>Add {partName(type).toLowerCase()}</Button>
    : tool === 'draw' && drawing ? <Button variant="primary" disabled={draft.length < 3} onClick={() => setClosed(true)}>Finish the outline</Button>
      : <Button variant="primary" disabled={!groups.length} onClick={next}>Choose materials</Button>

  return (
    <Workspace
      ratio={image.width / image.height} stage={stage} action={action}
      tools={<Tools tools={tools} tool={tool} onPick={pickTool} undo={history.length && !drawing ? undo : null} />}
      back={!drawing && <Button variant="quiet" onClick={() => go('photo')}>Back to photo</Button>}
    >
      {panel}
    </Workspace>
  )
}
