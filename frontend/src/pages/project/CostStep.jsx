import { ChevronDown } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'

import { Button, Notice, NumberField } from '../../components/ui.jsx'
import { api } from '../../services/api.js'
import { useCount } from '../../services/count.js'
import { exact, inr, num, plural } from '../../services/format.js'
import ScaleDialog from './ScaleDialog.jsx'

const DEEP = ['pillar', 'balcony', 'parapet', 'railing']

/** What the sizes rest on, in words. */
function scaleWords(calibration, scale) {
  const near = 'Parts nearer the camera come out too large. Type any real size you know.'
  if (calibration?.mode === 'plane') return [`Sized from a ${num(calibration.width_ft)} by ${num(calibration.height_ft)} ft rectangle`, 'Corrected for the angle of the photo.']
  if (calibration) return [`Sized from ${calibration.basis === 'known' ? 'your' : 'a usual'} ${calibration.label.toLowerCase()}, ${num(calibration.length_ft)} ft`, near]
  const [, kind, ft] = scale.note.match(/tallest (door|window) is ([\d.]+) ft/) ?? []
  const title = kind ? `Sized from a usual ${ft} ft ${kind}` : 'Sized from the number of floors'
  return [title, `A guess until you measure one thing. ${near}`]
}

function Sum({ line }) {
  // "80.47 sq ft + 10% = 88.52 sq ft" reads better with the word
  const formula = line.quantity.formula.replace(/% = /, '% wastage = ')
  return <p className="nums text-[15px]">{formula}. Material {exact(line.material_cost)} + labour {exact(line.labour_cost)}.</p>
}

/** Sizes and rates of one part. Without a cost line, as for windows, only its size. Everything typed here goes straight into the total. */
function PartEditor({ line, row, edited, onSize, onRate }) {
  const railing = row.type === 'railing'
  const size = (patch) => {
    const next = Object.entries({ ...row.manual, ...patch }).filter(([, v]) => v !== null && v !== undefined)
    onSize({ region_id: row.region_id, ...Object.fromEntries(next) })
  }
  const rate = (key) => (v) => v !== null && onRate({ [key]: v })
  const typed = ['width_ft', 'height_ft', 'area_ft', 'length_ft', 'depth_ft', 'exposed_sides'].some((k) => row.manual[k])
  const grid = 'grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5'
  return (
    <div className="appear space-y-3 pb-4 sm:pl-8.5">
      <div className={grid}>
        <NumberField label="Width, ft" value={row.width_ft} onCommit={(v) => size({ width_ft: v })} />
        <NumberField label="Height, ft" value={row.height_ft} onCommit={(v) => size({ height_ft: v })} />
        {row.type === 'pillar' && (
          <label className="block text-sm"><span className="mb-1.5 block font-medium">Sides</span>
            <select value={row.exposed_sides} onChange={(e) => size({ exposed_sides: Number(e.target.value) })} className="field text-base">{[1, 2, 3, 4].map((n) => <option key={n}>{n}</option>)}</select>
          </label>
        )}
        {line && <NumberField label={`Material, ₹/${line.rate_unit}`} value={line.material_rate} onCommit={rate('material_rate')} />}
        {line && <NumberField label={`Labour, ₹/${line.measure_unit}`} value={line.labour_rate} onCommit={rate('labour_rate')} />}
        {!line && DEEP.includes(row.type) && <NumberField label="Side depth, ft" value={row.depth_ft} onCommit={(v) => size({ depth_ft: v })} />}
      </div>
      {line && <Sum line={line} />}
      <p className="text-sm text-muted">How it was measured: <span className="font-medium text-ink">{row.method_label}</span>. {row.note}.</p>
      {(row.openings_area > 0 || row.overlap_area > 0) && !railing && (
        <p className="nums text-sm text-muted">Already taken off: {[row.openings_area > 0 && `${num(row.openings_area)} sq ft of windows and doors`, row.overlap_area > 0 && `${num(row.overlap_area)} sq ft behind other parts`].filter(Boolean).join(', ')}.</p>
      )}
      {line && <details>
        <summary className="underlined inline-flex h-10 items-center text-sm text-muted hover:text-ink">Wastage{line.calc_type === 'paint' ? ', coats and coverage' : line.calc_type === 'tile' ? ' and tile size' : line.calc_type === 'area' ? ' and coverage' : ''}{DEEP.includes(row.type) ? ', side depth' : ''}</summary>
        <div className={`${grid} pt-1`}>
          <NumberField label="Wastage, %" max={100} value={line.wastage_pct} onCommit={rate('wastage_pct')} />
          {line.calc_type === 'paint' && <NumberField label="Coats" min={1} max={6} step={1} value={line.coats} onCommit={rate('coats')} />}
          {line.calc_type === 'paint' && <NumberField label="Sq ft per litre" value={line.coverage} onCommit={rate('coverage')} />}
          {line.calc_type === 'area' && <NumberField label="Sq ft covered per sq ft" min={0.01} value={line.coverage} onCommit={rate('coverage')} />}
          {line.calc_type === 'tile' && <NumberField label="Tile width, ft" value={line.tile_width_ft} onCommit={rate('tile_width_ft')} />}
          {line.calc_type === 'tile' && <NumberField label="Tile height, ft" value={line.tile_height_ft} onCommit={rate('tile_height_ft')} />}
          {DEEP.includes(row.type) && <NumberField label="Side depth, ft" value={row.depth_ft} onCommit={(v) => size({ depth_ft: v })} />}
        </div>
      </details>}
      {(typed || edited) && (
        <div className="flex flex-wrap items-center gap-x-6 text-sm">
          {typed && <label className="flex min-h-10 items-center gap-2.5"><input type="checkbox" className="size-5 accent-ink" checked={Boolean(row.manual.on_site)} onChange={(e) => size({ on_site: e.target.checked })} />I measured this on site</label>}
          {typed && <button type="button" className="underlined h-10 text-muted hover:text-ink" onClick={() => onSize({ region_id: row.region_id })}>Use the photo&apos;s size again</button>}
          {edited && <button type="button" className="underlined h-10 text-muted hover:text-ink" onClick={() => onRate({ reset_rates: true })}>Use the sample rates again</button>}
        </div>
      )}
    </div>
  )
}

function Bars({ categories }) {
  const list = [...categories].sort((a, b) => b.total_cost - a.total_cost)
  return (
    <ul className="space-y-4">
      {list.map((c) => (
        <li key={c.category}>
          <p className="nums flex justify-between"><span>{c.category}</span><span className="font-semibold">{inr(c.total_cost)}</span></p>
          <p className="nums text-sm text-muted">{inr(c.material_cost)} material, {inr(c.labour_cost)} labour</p>
          <span aria-hidden className="mt-1.5 block h-2.5 rounded-full bg-ink transition-[width] duration-500 ease-out" style={{ width: `${Math.max(2, (c.total_cost / (list[0].total_cost || 1)) * 100)}%` }} />
        </li>
      ))}
    </ul>
  )
}

/** Parts that cost nothing here but still have a size: windows and doors, and parts that stay as they are. */
function OtherSizes({ rows, onSize }) {
  const [open, setOpen] = useState(null)
  return (
    <details className="mt-6 border-t border-line pt-1">
      <summary className="underlined flex min-h-11 items-center text-[15px] text-muted hover:text-ink">Sizes of {plural(rows.length, 'other part')}, such as windows and doors</summary>
      <ul className="divide-y divide-line">
        {rows.map((r) => (
          <li key={r.region_id}>
            <button type="button" aria-expanded={open === r.region_id} onClick={() => setOpen(open === r.region_id ? null : r.region_id)} className="group flex min-h-12 w-full items-center justify-between gap-4 py-2.5 text-left">
              <span className="min-w-0 truncate font-medium group-hover:underline">{r.name}</span>
              <span className="nums shrink-0 text-[15px] text-muted">{r.type === 'railing' ? `${num(r.length_ft)} ft` : `${num(r.net_area)} sq ft`}</span>
            </button>
            {open === r.region_id && <PartEditor row={r} onSize={onSize} />}
          </li>
        ))}
      </ul>
    </details>
  )
}

const NotIncluded = ({ className }) => (
  <div className={`text-[15px] ${className}`}>
    <h2 className="text-base leading-snug tracking-normal">Not included</h2>
    <p className="mt-1 text-muted">Scaffolding, wall repair, demolition, transport and taxes.</p>
  </div>
)

export default function CostStep({ project, design, act, go }) {
  const [estimate, setEstimate] = useState(null)
  const [failed, setFailed] = useState(false)
  const [open, setOpen] = useState(null)
  const [order, setOrder] = useState([])
  const [measuring, setMeasuring] = useState(false)
  const total = useCount(estimate?.grand_total)

  const load = useCallback(async () => {
    const e = await api.estimate(project.id, design.id)
    setEstimate(e)
    return e
  }, [project.id, design.id])
  const sort = (e) => setOrder([...e.lines].sort((a, b) => b.total_cost - a.total_cost).map((x) => x.assignment_id))

  useEffect(() => {
    let live = true
    // Through act, so a material change that is still being saved is counted
    act(() => api.estimate(project.id, design.id), { quiet: true }).then((e) => {
      if (!live) return
      setFailed(!e)
      if (e) { setEstimate(e); sort(e) }
    })
    return () => { live = false }
  }, [act, project.id, design.id])

  /** Save, add up again, then refresh the project so its status and totals match. */
  const change = (save) => act(async () => {
    await save()
    await load()
    return api.project(project.id)
  })
  const saveSize = (region) => change(() => api.saveMeasurements(project.id, { regions: [region] }))

  if (failed) return <main className="mx-auto w-full max-w-md px-4 py-20"><Notice kind="bad">The cost could not be worked out. Reload the page to try again.</Notice></main>
  const ready = estimate?.design_id === design.id
  const lines = ready ? [...estimate.lines].sort((a, b) => order.indexOf(a.assignment_id) - order.indexOf(b.assignment_id)) : []
  const rows = ready ? Object.fromEntries(estimate.measurements.regions.map((r) => [r.region_id, r])) : {}
  const costed = new Set(lines.map((x) => x.region_id))
  const others = ready ? estimate.measurements.regions.filter((r) => !costed.has(r.region_id)) : []
  const [title, note] = ready ? scaleWords(project.calibration, estimate.measurements.scale) : []
  const toggle = (id) => { if (open === id) { setOpen(null); sort(estimate) } else setOpen(id) }

  return (
    <main className="grid flex-1 grid-cols-[minmax(0,1fr)] max-lg:content-start lg:min-h-0 lg:grid-cols-[minmax(19rem,30rem)_minmax(0,1fr)]">
      <section aria-label="Total" className="flex flex-col gap-7 px-4 pt-6 sm:px-6 lg:overflow-y-auto lg:bg-wash lg:px-10 lg:py-8.5">
        <div>
          <p className="flex min-w-0 items-center gap-1">
            {project.designs.length > 1 ? (
              <span className="relative inline-flex min-w-0 items-center">
                <select aria-label="Design" value={design.id} onChange={(e) => act(() => api.updateProject(project.id, { active_design_id: e.target.value }))} className="max-w-52 appearance-none truncate rounded bg-transparent py-1 pr-5 font-medium hover:underline">
                  {project.designs.filter((d) => d.assignments.length || d.id === design.id).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                </select>
                <ChevronDown size={16} aria-hidden className="pointer-events-none absolute right-0" />
              </span>
            ) : <span>{design.name}</span>}
            <span className="shrink-0 text-muted">planning estimate</span>
          </p>
          <p className="price nums mt-3 text-[3.25rem] lg:text-[4.75rem]" aria-hidden>{ready ? inr(total) : <span className="skeleton inline-block h-14 w-64" />}</p>
          <p className="sr-only" aria-live="polite">{ready ? `Total ${inr(estimate.grand_total)}` : 'Working out the cost'}</p>
          {ready && <p className="nums mt-4 text-muted">{inr(estimate.material_cost)} material and {inr(estimate.labour_cost)} labour</p>}
        </div>
        {ready && (
          <>
            <div className="max-lg:hidden"><Bars categories={estimate.categories} /></div>
            <div className="border-t border-[#d2d2ce] pt-5 max-lg:border-line max-lg:pt-4">
              <h2 className="text-base leading-snug tracking-normal">{title}</h2>
              <p className="mt-1 text-[15px] text-muted">{note}</p>
              <p className="flex flex-wrap gap-x-5 text-[15px]">
                <button type="button" onClick={() => setMeasuring(true)} className="underlined h-11">{project.calibration ? 'Measure something else' : 'Measure one thing'}</button>
                {project.calibration && <button type="button" onClick={() => change(() => api.saveMeasurements(project.id, { clear_calibration: true }))} className="underlined h-11 text-muted hover:text-ink">Remove this size</button>}
              </p>
            </div>
            <NotIncluded className="mt-auto max-lg:hidden" />
          </>
        )}
      </section>

      <section aria-label="Parts" className="flex min-h-0 flex-col">
        <div className="flex-1 px-4 py-6 sm:px-6 lg:min-h-0 lg:overflow-y-auto lg:px-10 lg:pt-7.5">
          <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
            <h2>{ready ? `${plural(lines.length, 'part')}, most expensive first` : <span className="skeleton inline-block h-7 w-72" />}</h2>
            <p className="text-sm text-muted">Sample rates. Open a part to use your contractor&apos;s.</p>
          </div>
          <ul className="divide-y divide-line">
            {lines.map((x) => {
              const on = open === x.assignment_id
              const a = design.assignments.find((q) => q.id === x.assignment_id)
              return (
                <li key={x.assignment_id} className={on ? 'relative z-10 -mx-2 my-1 rounded-xl border-2 border-ink px-2 sm:-mx-5 sm:px-4.5' : ''}>
                  <button type="button" aria-expanded={on} onClick={() => toggle(x.assignment_id)} className="group flex min-h-12 w-full items-center gap-3 py-2.5 text-left sm:gap-4">
                    <i aria-hidden className="size-9 shrink-0 rounded-lg border border-ink/20 sm:size-4.5 sm:rounded-[5px]" style={{ background: x.color }} />
                    <span className="min-w-0 flex-1 sm:flex sm:items-baseline sm:gap-4">
                      <span className="block truncate font-medium group-hover:underline sm:w-[38%] sm:shrink-0">{x.region_name}</span>
                      <span className="nums block truncate text-[15px] text-muted"><span className="sm:hidden">{num(x.measure)} {x.calc_type === 'length' ? 'ft' : 'sq ft'}, </span>{x.material_name}</span>
                    </span>
                    <span className="nums shrink-0 text-right text-[15px] text-muted max-sm:hidden">{num(x.measure)} {x.calc_type === 'length' ? 'ft' : 'sq ft'}</span>
                    <span className="nums w-20 shrink-0 text-right font-semibold">{inr(x.total_cost)}</span>
                  </button>
                  {on && <PartEditor line={x} row={rows[x.region_id]} edited={a?.rates_edited} onSize={saveSize} onRate={(body) => change(() => api.updateAssignment(project.id, x.assignment_id, body))} />}
                </li>
              )
            })}
            {!ready && [1, 2, 3, 4, 5, 6].map((n) => <li key={n} className="py-3"><div className="skeleton h-6" /></li>)}
          </ul>
          {ready && estimate.regions_without_material.length > 0 && (
            <p className="mt-4 text-[15px] text-muted">Not counted, because they stay as they are: {estimate.regions_without_material.join(', ')}.</p>
          )}
          {ready && others.length > 0 && <OtherSizes rows={others} onSize={saveSize} />}
          {ready && estimate.warnings.map((w) => <Notice key={w} className="mt-3">{w}</Notice>)}
          {ready && lines.length > 0 && <div className="mt-8 lg:hidden"><h2 className="mb-4 text-base leading-snug tracking-normal">Cost by kind</h2><Bars categories={estimate.categories} /></div>}
          {ready && <NotIncluded className="mt-8 lg:hidden" />}
        </div>
        <div className="flex items-center justify-between gap-4 bg-white px-4 py-3 max-lg:sticky max-lg:bottom-0 max-lg:z-20 max-lg:border-t max-lg:border-line sm:px-6 lg:px-10 lg:pb-5">
          <Button variant="quiet" className="-ml-3" onClick={() => go('design')}>Back<span className="-ml-1.5 max-sm:hidden">to design</span></Button>
          <Button variant="primary" className="lg:w-70" disabled={!lines.length} onClick={() => go('report')}>Make the report</Button>
        </div>
      </section>
      {measuring && <ScaleDialog project={project} onClose={() => setMeasuring(false)} onSaved={() => { setMeasuring(false); change(() => Promise.resolve()) }} />}
    </main>
  )
}
