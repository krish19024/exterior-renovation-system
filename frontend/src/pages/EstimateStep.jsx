import { RotateCcw, Ruler, Scan } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'

import { useApp } from '../App.jsx'
import DesignTabs from '../components/DesignTabs.jsx'
import PhotoCanvas from '../components/PhotoCanvas.jsx'
import { Badge, Button, Field, IconButton, Loading, Notice, NumberCell, useToast } from '../components/ui.jsx'
import { api } from '../services/api.js'
import { inr, num, REGION_STYLE } from '../services/format.js'

const METHOD_TONE = { user_measured: 'good', reference_estimate: 'good', manual_correction: 'plain', assumption_estimate: 'warn' }

const references = (d) => [
  { label: 'Door height', standard: d.door_height_ft },
  { label: 'Door width', standard: 3 },
  { label: 'Window height', standard: d.window_height_ft },
  { label: 'Front wall width' },
  { label: 'Total building height' },
  { label: 'Something else' },
]

function ScaleTool({ project, onDone, onCancel }) {
  const { caps } = useApp()
  const toast = useToast()
  const options = references(caps.defaults)
  const [mode, setMode] = useState('line')
  const [marks, setMarks] = useState([])
  const [kind, setKind] = useState(options[0].label)
  const [length, setLength] = useState('')
  const [dims, setDims] = useState({ w: '', h: '' })
  const [unknown, setUnknown] = useState(false)
  const [busy, setBusy] = useState(false)
  const need = mode === 'line' ? 2 : 4
  const standard = options.find((o) => o.label === kind)?.standard
  const assumed = unknown && Boolean(standard)

  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    const points = marks.map((q) => q.map((v) => Math.round(v * 10) / 10))
    const calibration = mode === 'line'
      ? { mode, points, length_ft: assumed ? standard : Number(length), basis: assumed ? 'assumed' : 'known', label: kind }
      : { mode, points, width_ft: Number(dims.w), height_ft: Number(dims.h), basis: 'known', label: 'Marked rectangle' }
    try { onDone(await api.saveMeasurements(project.id, { calibration })) } catch (err) { toast.bad(err); setBusy(false) }
  }

  return (
    <div className="grid gap-5 lg:grid-cols-[1fr_320px]">
      <PhotoCanvas image={project.image} tool={marks.length < need ? 'mark' : 'select'} marks={marks} onMark={(i, at) => setMarks((m) => m.map((q, j) => (j === i ? at : q)))} onPoint={(at) => setMarks((m) => [...m, at])} label="Photo. Mark a known size" />
      <form onSubmit={save} className="space-y-4">
        <div role="group" aria-label="Way to set the scale" className="flex rounded-lg border border-line p-1">
          {[['line', 'One length', Ruler], ['plane', 'Four corners', Scan]].map(([k, t, Icon]) => <button key={k} type="button" aria-pressed={mode === k} onClick={() => { setMode(k); setMarks([]) }} className={`flex h-9 flex-1 items-center justify-center gap-2 rounded-md text-sm font-semibold ${mode === k ? 'bg-brand text-white' : 'hover:bg-brand-soft'}`}><Icon size={16} aria-hidden />{t}</button>)}
        </div>
        <p className="text-muted">
          {mode === 'line' ? 'Click both ends of something you can measure, such as the door height.' : 'For photos taken at an angle. Click the 4 corners of a flat rectangle on the wall, such as a window frame.'}
          {' '}<strong className="text-ink">{marks.length} of {need} marked.</strong>
        </p>
        {mode === 'line' ? (
          <>
            <Field label="What did you mark?"><select value={kind} onChange={(e) => setKind(e.target.value)} className="field w-full">{options.map((o) => <option key={o.label}>{o.label}</option>)}</select></Field>
            <Field label="Real length in feet"><input type="number" min="0.1" max="500" step="any" required={!assumed} disabled={assumed} value={assumed ? standard : length} onChange={(e) => setLength(e.target.value)} className="field w-full" /></Field>
            {standard && <label className="flex items-start gap-2 text-sm"><input type="checkbox" checked={unknown} onChange={(e) => setUnknown(e.target.checked)} className="mt-0.5 size-4 accent-brand" /> I don't know it. Use the standard {standard} ft and mark results as assumed.</label>}
          </>
        ) : (
          <div className="grid grid-cols-2 gap-3">
            <Field label="Width in feet"><input type="number" min="0.1" max="500" step="any" required value={dims.w} onChange={(e) => setDims({ ...dims, w: e.target.value })} className="field w-full" /></Field>
            <Field label="Height in feet"><input type="number" min="0.1" max="500" step="any" required value={dims.h} onChange={(e) => setDims({ ...dims, h: e.target.value })} className="field w-full" /></Field>
          </div>
        )}
        <div className="flex flex-wrap gap-2">
          <Button type="submit" variant="primary" busy={busy} disabled={marks.length < need}>Save scale</Button>
          {marks.length > 0 && <Button onClick={() => setMarks([])}>Clear marks</Button>}
          <Button variant="ghost" onClick={onCancel}>Cancel</Button>
        </div>
      </form>
    </div>
  )
}

const TH = ({ children, right }) => <th scope="col" className={`px-2.5 py-2 text-sm font-semibold whitespace-nowrap text-muted ${right ? 'text-right' : 'text-left'}`}>{children}</th>
const TD = ({ children, right, className = '' }) => <td className={`px-2.5 py-2 align-middle ${right ? 'text-right whitespace-nowrap' : ''} ${className}`}>{children}</td>

function Measurements({ rows, onSave }) {
  const change = (row, patch) => {
    const next = { ...row.manual, ...patch }
    onSave([{ region_id: row.region_id, ...Object.fromEntries(Object.entries(next).filter(([, v]) => v !== null && v !== undefined)) }])
  }
  return (
    <div className="panel relative overflow-x-auto">
      <table className="w-full min-w-[980px]">
        <thead><tr className="border-b border-line"><TH>Section</TH><TH right>Width ft</TH><TH right>Height ft</TH><TH right>Depth ft</TH><TH right>Openings</TH><TH right>Overlaps</TH><TH right>Net size</TH><TH>How measured</TH><TH><span className="sr-only">Reset</span></TH></tr></thead>
        <tbody className="divide-y divide-line">
          {rows.map((r) => {
            const typed = Object.keys(r.manual).some((k) => k !== 'on_site')
            const sized = ['width_ft', 'height_ft', 'area_ft', 'length_ft'].some((k) => r.manual[k])
            const rail = r.type === 'railing'
            const deep = ['pillar', 'balcony', 'parapet', 'railing'].includes(r.type)
            return (
              <tr key={r.region_id}>
                <TD><span className="flex items-center gap-2 font-medium"><span className="size-3 shrink-0 rounded-sm border border-ink/40" style={{ background: REGION_STYLE[r.type].color }} />{r.name}</span></TD>
                <TD right><NumberCell label={`${r.name} width in feet`} value={r.width_ft} onCommit={(v) => change(r, { width_ft: v })} /></TD>
                <TD right><NumberCell label={`${r.name} height in feet`} value={r.height_ft} onCommit={(v) => change(r, { height_ft: v })} /></TD>
                <TD right>
                  {deep ? (
                    <span className="inline-flex gap-1.5">
                      {r.type === 'pillar' && (
                        <select aria-label={`${r.name}: exposed sides`} title="Exposed sides" value={r.exposed_sides} onChange={(e) => change(r, { exposed_sides: Number(e.target.value) })} className="field w-22 px-1.5 text-sm">
                          {[1, 2, 3, 4].map((n) => <option key={n} value={n}>{n} side{n > 1 ? 's' : ''}</option>)}
                        </select>
                      )}
                      <NumberCell label={`${r.name} side depth in feet`} value={r.depth_ft} placeholder="0" className="w-20" onCommit={(v) => change(r, { depth_ft: v })} />
                    </span>
                  ) : <span className="text-muted">-</span>}
                </TD>
                <TD right>{r.openings_area ? `-${num(r.openings_area)}` : '-'}</TD>
                <TD right>{r.overlap_area ? `-${num(r.overlap_area)}` : '-'}</TD>
                <TD right className="font-semibold">{rail ? `${num(r.length_ft)} running ft` : `${num(r.net_area)} sq ft`}</TD>
                <TD><span title={r.note}><Badge tone={METHOD_TONE[r.method]}>{r.method_label}</Badge></span>
                  {sized && <label className="mt-1 flex items-center gap-1.5 text-xs whitespace-nowrap"><input type="checkbox" className="accent-brand" checked={Boolean(r.manual.on_site)} onChange={(e) => change(r, { on_site: e.target.checked })} />Measured on site</label>}
                </TD>
                <TD>{typed && <IconButton icon={RotateCcw} label={`Go back to the photo estimate for ${r.name}`} onClick={() => onSave([{ region_id: r.region_id }])} />}</TD>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function CostTable({ lines, assignments, onChange }) {
  return (
    <div className="panel relative overflow-x-auto">
      <table className="w-full min-w-[1240px]">
        <thead><tr className="border-b border-line"><TH>Section and material</TH><TH right>Size</TH><TH right>Coverage</TH><TH right>Coats</TH><TH right>Wastage %</TH><TH right>Quantity</TH><TH right>Material rate</TH><TH right>Material</TH><TH right>Labour rate</TH><TH right>Labour</TH><TH right>Total</TH><TH><span className="sr-only">Reset</span></TH></tr></thead>
        <tbody className="divide-y divide-line">
          {lines.map((x) => {
            const a = assignments.find((q) => q.id === x.assignment_id)
            const set = (body) => onChange(x.assignment_id, body)
            const required = (key) => (v) => v !== null && set({ [key]: v })
            return (
              <tr key={x.assignment_id}>
                <TD><span className="block font-medium">{x.region_name}</span><span className="block text-sm text-muted">{x.material_name}</span></TD>
                <TD right>{num(x.measure)} {x.measure_unit}</TD>
                <TD right>
                  {x.calc_type === 'paint' ? <NumberCell label={`${x.region_name}: sq ft covered per litre`} className="w-20" value={x.coverage} onCommit={required('coverage')} />
                    : x.calc_type === 'tile' ? <span className="inline-flex items-center gap-1"><NumberCell label={`${x.region_name}: tile width in feet`} className="w-16" value={x.tile_width_ft} onCommit={required('tile_width_ft')} />x<NumberCell label={`${x.region_name}: tile height in feet`} className="w-16" value={x.tile_height_ft} onCommit={required('tile_height_ft')} /></span>
                      : <span className="text-muted">-</span>}
                </TD>
                <TD right>{x.calc_type === 'paint' ? <NumberCell label={`${x.region_name}: number of coats`} className="w-16" min={1} step={1} value={x.coats} onCommit={required('coats')} /> : <span className="text-muted">-</span>}</TD>
                <TD right><NumberCell label={`${x.region_name}: wastage percent`} className="w-18" value={x.wastage_pct} onCommit={required('wastage_pct')} /></TD>
                <TD right><span title={x.quantity.formula}>{num(x.quantity.final)} {x.quantity.unit}</span></TD>
                <TD right><NumberCell label={`${x.region_name}: material rate in rupees per ${x.rate_unit}`} value={x.material_rate} onCommit={required('material_rate')} /><span className="block text-xs text-muted">per {x.rate_unit}</span></TD>
                <TD right>{inr(x.material_cost)}</TD>
                <TD right><NumberCell label={`${x.region_name}: labour rate in rupees per ${x.measure_unit}`} value={x.labour_rate} onCommit={required('labour_rate')} /><span className="block text-xs text-muted">per {x.measure_unit}</span></TD>
                <TD right>{inr(x.labour_cost)}</TD>
                <TD right className="font-semibold">{inr(x.total_cost)}</TD>
                <TD>{a?.rates_edited && <IconButton icon={RotateCcw} label={`Reset rates for ${x.region_name}`} onClick={() => set({ reset_rates: true })} />}</TD>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

export function CategoryTotals({ estimate }) {
  return (
    <table className="w-full">
      <thead><tr className="border-b border-line"><TH>Category</TH><TH right>Material</TH><TH right>Labour</TH><TH right>Total</TH></tr></thead>
      <tbody className="divide-y divide-line">
        {estimate.categories.map((c) => <tr key={c.category}><TD>{c.category}</TD><TD right>{inr(c.material_cost)}</TD><TD right>{inr(c.labour_cost)}</TD><TD right className="font-semibold">{inr(c.total_cost)}</TD></tr>)}
      </tbody>
      <tfoot><tr className="border-t-2 border-ink bg-brand-soft font-semibold"><TD>Grand total</TD><TD right>{inr(estimate.material_cost)}</TD><TD right>{inr(estimate.labour_cost)}</TD><TD right className="text-lg">{inr(estimate.grand_total)}</TD></tr></tfoot>
    </table>
  )
}

export default function EstimateStep({ project, act, setProject }) {
  const design = project.designs.find((d) => d.id === project.active_design_id)
  const [estimate, setEstimate] = useState(null)
  const [error, setError] = useState(null)
  const [scaling, setScaling] = useState(false)

  const load = useCallback(async () => {
    const e = await api.estimate(project.id, design.id)
    setEstimate(e)
    return e
  }, [project.id, design.id])

  useEffect(() => {
    let live = true
    // Through act, so a material change that is still being saved is counted
    act(() => api.estimate(project.id, design.id)).then((e) => {
      if (!live) return
      if (e) setEstimate(e)
      else setError('The estimate could not be calculated. Reload the page to try again.')
    })
    return () => { live = false }
  }, [act, project.id, design.id])

  /** Save, recalculate, then refresh the project so its status and design totals match. */
  const change = (save) => act(async () => {
    await save()
    await load()
    return api.project(project.id)
  })

  if (error) return <Notice kind="bad">{error}</Notice>
  if (!estimate || estimate.design_id !== design.id) return <Loading>Calculating</Loading>
  const { measurements: m } = estimate

  return (
    <div className="space-y-14">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <DesignTabs project={project} act={act} />
        <p className="sm:text-right" aria-live="polite"><span className="block text-sm text-muted">Estimated total</span><span className="text-5xl leading-none font-semibold tracking-tight tabular-nums">{inr(estimate.grand_total)}</span></p>
      </div>

      <section>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <div><h2 className="text-2xl sm:text-3xl">Photo scale</h2><p className="mt-2 flex flex-wrap items-center gap-2 text-muted"><Badge tone={METHOD_TONE[m.scale.method]}>{m.scale.method_label}</Badge> {m.scale.note}</p></div>
          {!scaling && (
            <span className="flex gap-2">
              {project.calibration && <Button variant="ghost" onClick={() => change(() => api.saveMeasurements(project.id, { clear_calibration: true }))}>Remove scale</Button>}
              <Button icon={Ruler} variant={project.calibration ? 'secondary' : 'primary'} onClick={() => setScaling(true)}>{project.calibration ? 'Set again' : 'Add one real measurement'}</Button>
            </span>
          )}
        </div>
        {scaling
          ? <div className="panel p-4"><ScaleTool project={project} onCancel={() => setScaling(false)} onDone={async () => { setScaling(false); await load(); setProject(await api.project(project.id)) }} /></div>
          : m.scale.method === 'assumption_estimate' && <Notice kind="warn">Sizes are based on a standard dimension, not on your house. Measuring one door makes every area more reliable.</Notice>}
      </section>

      <section>
        <h2 className="text-2xl sm:text-3xl">Areas</h2>
        <p className="mt-2 mb-4 max-w-[80ch] text-muted">Type over any size you know. One side alone keeps the shape you marked, both sides make a full rectangle. Openings and overlaps are taken out, so nothing is counted twice.</p>
        <Measurements rows={m.regions} onSave={(regions) => change(() => api.saveMeasurements(project.id, { regions }))} />
        <dl className="mt-3 flex flex-wrap gap-x-8 gap-y-2 text-sm">
          {[['Walls', m.summary.wall_area, 'sq ft'], ['Balconies', m.summary.balcony_area, 'sq ft'], ['Pillars', m.summary.pillar_area, 'sq ft'], ['Cladding, tiles and panels', estimate.cladding_area, 'sq ft'], ['Railings', m.summary.railing_length, 'running ft']].map(([k, v, u]) => <div key={k}><dt className="text-muted">{k}</dt><dd className="font-semibold tabular-nums">{num(v)} {u}</dd></div>)}
        </dl>
      </section>

      <section>
        <h2 className="text-2xl sm:text-3xl">Quantities and costs</h2>
        <p className="mt-2 mb-4 max-w-[80ch] text-muted">Sample rates, not market quotes. Replace them with your contractor's rates and the total updates.</p>
        {estimate.lines.length ? <CostTable lines={estimate.lines} assignments={design.assignments} onChange={(id, body) => change(() => api.updateAssignment(project.id, id, body))} /> : <Notice kind="warn">This design has no materials yet. Go back to Materials to choose some.</Notice>}
        {estimate.regions_without_material.length > 0 && <Notice className="mt-3">Not included, no material chosen: {estimate.regions_without_material.join(', ')}.</Notice>}
      </section>

      {estimate.warnings.length > 0 && <div className="space-y-2">{estimate.warnings.map((w) => <Notice key={w} kind="warn">{w}</Notice>)}</div>}

      {estimate.lines.length > 0 && <section className="max-w-3xl"><h2 className="mb-4 text-2xl sm:text-3xl">Totals by category</h2><div className="panel relative overflow-x-auto"><CategoryTotals estimate={estimate} /></div><p className="mt-2 text-sm text-muted">Scaffolding, wall repair, demolition, transport and taxes are not included.</p></section>}
    </div>
  )
}
