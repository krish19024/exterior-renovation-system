import { useEffect, useRef, useState } from 'react'

import { Button } from '../../components/ui.jsx'
import { api } from '../../services/api.js'
import { groupsOf, inr, partName } from '../../services/format.js'

/** The materials that differ between the designs on screen, by kind of part. */
function differences(regions, designs) {
  const named = (design, group) => {
    const names = new Set(group.regions.map((r) => design.assignments.find((a) => a.region_id === r.id)?.material_name ?? 'As it is'))
    return names.size > 1 ? `${names.size} materials` : [...names][0]
  }
  return groupsOf(regions)
    .map((g) => ({ type: g.type, count: g.regions.length, names: designs.map((d) => named(d, g)) }))
    .filter((row) => new Set(row.names).size > 1)
}

export default function CompareStep({ project, design, act, go }) {
  const { image, designs, regions } = project
  const ready = designs.filter((d) => d.assignments.length)
  const [other, setOther] = useState(() => ready.find((d) => d.id !== design.id)?.id)
  const [totals, setTotals] = useState({})
  const second = ready.find((d) => d.id === other)
  const pair = (second ? [design, second] : [design]).sort((a, b) => a.version - b.version)
  const rows = pair.length === 2 ? differences(regions, pair) : []
  const working = useRef(new Set())

  // Both pictures and both totals have to be up to date before they are compared
  useEffect(() => {
    for (const d of pair) {
      if (d.assignments.length && (!d.image_url || (d.stale && d.shown === 'overlay')) && !working.current.has(d.id)) {
        working.current.add(d.id)
        act(() => api.redesign(project.id, d.id, 'overlay'))
      }
      if (totals[d.id] === undefined) api.prices(project.id, d.id).then((p) => setTotals((t) => ({ ...t, [d.id]: p.total }))).catch(() => {})
    }
  })

  const cost = (d) => totals[d.id]
  const use = async (d) => { if (d.id === design.id || await act(() => api.updateProject(project.id, { active_design_id: d.id }))) go('design') }

  return (
    <main className="flex flex-1 flex-col lg:min-h-0 lg:overflow-y-auto">
      <h2 className="sr-only">Compare designs</h2>
      <div className="grid flex-1 gap-1 sm:grid-cols-2">
        {pair.map((d, i) => {
          const diff = pair.length === 2 && cost(pair[0]) !== undefined && cost(pair[1]) !== undefined ? cost(d) - cost(pair[1 - i]) : null
          const cheaper = diff !== null && diff <= 0 && !(diff === 0 && i)
          return (
            <section key={d.id} aria-label={d.name} className="flex flex-col">
              <div className="relative min-h-56 flex-1 bg-[#ecebe8] max-lg:aspect-4/3 max-lg:flex-none">
                <img src={d.image_url ?? image.url} alt={`Your house with ${d.name}`} className="absolute inset-0 size-full object-cover object-top" />
              </div>
              <div className="flex flex-wrap items-start justify-between gap-x-8 gap-y-5 px-4 py-6 sm:px-6 xl:px-10">
                <div>
                  {ready.length > 2 ? (
                    <select
                      aria-label={i ? 'Design on the right' : 'Design on the left'} value={d.id} className="-ml-1 max-w-60 truncate rounded bg-transparent py-1 pr-1 text-lg font-semibold hover:underline"
                      onChange={(e) => (d.id === design.id ? act(() => api.updateProject(project.id, { active_design_id: e.target.value })) : setOther(e.target.value))}
                    >
                      {ready.filter((x) => x.id === d.id || !pair.includes(x)).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
                    </select>
                  ) : <h3 className="text-lg">{d.name}</h3>}
                  <p className="price nums mt-1.5 text-[2.625rem]">{cost(d) === undefined ? <span className="skeleton inline-block h-9 w-40" /> : inr(cost(d))}</p>
                  <p className="nums mt-2 text-[15px] text-muted">{diff === null ? ' ' : diff === 0 ? 'Both cost the same' : `Costs ${inr(Math.abs(diff))} ${diff < 0 ? 'less' : 'more'}`}</p>
                </div>
                {rows.length > 0 && (
                  <dl className="grid grid-cols-[auto_1fr] gap-x-5 gap-y-1.5 text-[15px] max-xl:order-3 max-xl:w-full">
                    {rows.slice(0, 4).map((r) => <div key={r.type} className="contents"><dt className="text-muted">{partName(r.type, r.count)}</dt><dd>{r.names[i]}</dd></div>)}
                  </dl>
                )}
                <Button variant={cheaper || pair.length < 2 ? 'primary' : 'secondary'} className="h-13 max-w-56 px-6" onClick={() => use(d)}><span className="truncate">Use {d.name}</span></Button>
              </div>
            </section>
          )
        })}
        {pair.length < 2 && (
          <div className="flex flex-col items-start justify-center gap-4 bg-wash p-10">
            <h3 className="text-2xl">Only one design so far</h3>
            <p className="max-w-sm text-muted">Copy it with the plus on the Design step, or describe another look, and compare the two here.</p>
            <Button onClick={() => go('design')}>Back to design</Button>
          </div>
        )}
      </div>
    </main>
  )
}
