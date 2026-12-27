import { Plus } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { Choice, Modal } from '../../components/ui.jsx'
import { api } from '../../services/api.js'
import { inr, isOpening, num, partName } from '../../services/format.js'
import { coverageText, fits, rateText, shortName } from '../../services/materials.js'

/** Saves once, when the picker closes. React's own onChange fires on every step while dragging. */
function ColorPicker({ value, onPick }) {
  const ref = useRef(null)
  useEffect(() => {
    const el = ref.current
    const done = () => el.value !== value && onPick(el.value)
    el.addEventListener('change', done)
    return () => el.removeEventListener('change', done)
  })
  return (
    <label title="Another colour" className="relative flex size-9 cursor-pointer items-center justify-center rounded-full border border-edge transition-colors hover:border-ink has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ink">
      <Plus size={16} aria-hidden />
      <input ref={ref} type="color" aria-label="Another colour" defaultValue={value} className="absolute inset-0 size-full cursor-pointer opacity-0" />
    </label>
  )
}

function Tile({ material, price, on, onPick, detail }) {
  return (
    <button type="button" aria-pressed={on} onClick={onPick} className="group block w-full min-w-0 rounded-[10px] text-left">
      <span className={`block h-22 overflow-hidden rounded-[10px] transition-shadow duration-150 ${on ? 'ring-2 ring-ink ring-offset-2' : 'group-hover:ring-2 group-hover:ring-edge group-hover:ring-offset-2'}`}>
        <img src={material.texture_url} alt="" loading="lazy" className="size-full object-cover" />
      </span>
      <span title={material.name} className={`mt-2.5 block text-sm leading-snug ${detail ? '' : 'truncate'}`}>{detail ? material.name : shortName(material)}</span>
      <span className="nums block text-sm leading-snug font-semibold">{price === undefined ? <span className="skeleton inline-block h-3.5 w-14 align-middle" /> : inr(price)}</span>
      {detail && <span className="mt-0.5 block text-[13px] leading-snug text-muted">{rateText(material)}. {coverageText(material)}</span>}
    </button>
  )
}

/** Materials for the chosen part, each with what it would cost right here. */
export default function MaterialPanel({ project, design, materials, prices, part, scope, onScope, several, onSeveral, act, pending, setPending }) {
  const [all, setAll] = useState(false)
  const [category, setCategory] = useState('All')
  const given = Object.fromEntries(design.assignments.map((a) => [a.region_id, a]))
  const group = project.regions.filter((r) => r.type === part.type)
  const regions = several ? project.regions.filter((r) => several.includes(r.id)) : scope === 'all' ? group : [part]
  const ids = regions.map((r) => r.id)
  const railing = part.type === 'railing'
  const one = partName(part.type).toLowerCase()
  const many = partName(part.type, 2).toLowerCase()

  const now = pending ?? given[part.id]
  const isOn = (m) => (pending ? pending.material_id === m.id : ids.every((id) => given[id]?.material_id === m.id))
  const material = materials.find((m) => m.id === now?.material_id)
  const priceOf = (m) => (prices ? ids.reduce((sum, id) => sum + (prices.sections[id]?.[m.id] ?? 0), 0) : undefined)

  const apply = async (material_id, color) => {
    setPending({ ids, material_id, color: color ?? materials.find((m) => m.id === material_id).color })
    await act(() => api.assign(project.id, { design_id: design.id, region_ids: ids, material_id, color }))
    setPending(null)
  }
  const clear = () => act(async () => {
    let last = null
    for (const id of ids) if (given[id]) last = await api.removeAssignment(project.id, given[id].id)
    return last
  })

  const suits = (m) => regions.every((r) => m.suitable_for.includes(r.type))
  const list = materials.filter((m) => fits(m, part.type)).sort((a, b) => suits(b) - suits(a))
  const short = list.slice(0, 6)
  if (material && !short.includes(material)) short.splice(5, 1, material)

  const categories = ['All', ...new Set(list.map((m) => m.category))]
  const inCategory = list.filter((m) => category === 'All' || m.category === category)
  const size = prices && ids.reduce((sum, id) => sum + (prices.measures[id]?.[railing ? 'length' : 'area'] ?? 0), 0)
  const words = several ? (several.length > 1 ? `these ${several.length} parts` : 'this part') : scope === 'all' ? `these ${group.length} ${many}` : `this ${one}`
  const tile = (m, detail) => <Tile key={m.id} material={m} price={priceOf(m)} on={isOn(m)} detail={detail} onPick={() => { setAll(false); if (!isOn(m)) apply(m.id) }} />
  const them = scope === 'all' || several?.length > 1

  return (
    <>
      <div>
        <h2 className="break-words">{several?.length > 1 ? `${several.length} parts` : scope === 'all' ? `All ${group.length} ${many}` : part.name}</h2>
        <p className="nums mt-1.5 text-muted">{size ? `${num(size)} ${railing ? 'running ft' : 'sq ft'}. ` : ''}Prices are for {words}.</p>
        {several && <p className="mt-1.5 text-[15px]">Click parts to add them or take them out.</p>}
      </div>
      {group.length > 1 && !several && (
        <Choice label="What to change" value={scope} onChange={onScope} options={[{ value: 'one', label: `This ${one}` }, { value: 'all', label: `All ${group.length} ${many}` }]} />
      )}
      <div className="grid grid-cols-2 gap-x-3 gap-y-4 max-lg:sm:grid-cols-3">{short.map((m) => tile(m))}</div>
      <div className="flex flex-wrap items-center gap-2">
        {material && material.palette.map((c) => (
          <button
            key={c} type="button" aria-label={`Colour ${c}`} aria-pressed={c === now.color} onClick={() => apply(material.id, c)}
            className={`size-9 rounded-full border border-ink/20 transition-shadow ${c === now.color ? 'ring-2 ring-ink ring-offset-2' : 'hover:ring-2 hover:ring-edge hover:ring-offset-2'}`} style={{ background: c }}
          />
        ))}
        {material && <ColorPicker key={now.color} value={now.color} onPick={(c) => apply(material.id, c)} />}
      </div>
      <div className="flex flex-wrap items-center gap-x-5 text-[15px] text-muted">
        <button type="button" onClick={() => setAll(true)} className="underlined h-11 hover:text-ink">All {list.length} materials</button>
        {material && !pending && <button type="button" onClick={clear} className="underlined h-11 hover:text-ink">Leave {them ? 'them' : 'it'} as {them ? 'they are' : 'it is'}</button>}
        {project.regions.some((r) => r.id !== part.id && !isOpening(r.type) && (r.type === 'railing') === railing) && <button type="button" aria-pressed={Boolean(several)} onClick={onSeveral} className="underlined h-11 hover:text-ink">{several ? 'Choose one part' : 'Choose several parts'}</button>}
      </div>
      {all && (
        <Modal wide title={`Materials for ${words}`} onClose={() => setAll(false)}>
          {categories.length > 2 && (
            <div role="radiogroup" aria-label="Kind of material" className="no-bar mb-5 flex gap-5 overflow-x-auto text-[15px]">
              {categories.map((c) => <button key={c} type="button" role="radio" aria-checked={c === category} onClick={() => setCategory(c)} className="h-11 shrink-0 border-y-3 border-transparent hover:underline aria-checked:border-b-ink aria-checked:font-semibold aria-checked:no-underline">{c}</button>)}
            </div>
          )}
          <div className="grid grid-cols-2 gap-x-4 gap-y-6 sm:grid-cols-4">
            {inCategory.map((m) => (
              <div key={m.id} className="min-w-0">
                {tile(m, true)}
                {m.description && <p className="mt-1 text-[13px] leading-snug text-muted">{m.description}</p>}
                {suits(m) && <p className="mt-1 text-[13px] font-medium">Suits {words}</p>}
                {(m.lifespan || m.maintenance || m.advice) && (
                  <details className="text-[13px] leading-snug text-muted">
                    <summary className="underlined flex min-h-9 items-center hover:text-ink">Lifespan and care</summary>
                    {m.lifespan && <p>Lasts {m.lifespan}</p>}
                    {m.maintenance && <p className="mt-1.5">{m.maintenance}</p>}
                    {m.advice && <p className="mt-1.5">{m.advice}</p>}
                  </details>
                )}
              </div>
            ))}
          </div>
          <p className="mt-6 text-sm text-muted">Material and labour together, at sample rates. You can type your contractor&apos;s rates on the Cost step.</p>
        </Modal>
      )}
    </>
  )
}
