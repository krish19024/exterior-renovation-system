import { Plus } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { Choice, Modal } from '../../components/ui.jsx'
import { api } from '../../services/api.js'
import { inr, num, partName } from '../../services/format.js'
import { coverageText, fits, shortName } from '../../services/materials.js'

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
    <button type="button" aria-pressed={on} onClick={onPick} className="group block min-w-0 rounded-[10px] text-left">
      <span className={`block h-22 overflow-hidden rounded-[10px] transition-shadow duration-150 ${on ? 'ring-2 ring-ink ring-offset-2' : 'group-hover:ring-2 group-hover:ring-edge group-hover:ring-offset-2'}`}>
        <img src={material.texture_url} alt="" loading="lazy" className="size-full object-cover" />
      </span>
      <span title={material.name} className={`mt-2.5 block text-sm leading-snug ${detail ? '' : 'truncate'}`}>{detail ? material.name : shortName(material)}</span>
      <span className="nums block text-sm leading-snug font-semibold">{price === undefined ? <span className="skeleton inline-block h-3.5 w-14 align-middle" /> : inr(price)}</span>
      {detail && <span className="mt-0.5 block text-[13px] leading-snug text-muted">{coverageText(material)}</span>}
    </button>
  )
}

/** Materials for the chosen part, each with what it would cost right here. */
export default function MaterialPanel({ project, design, materials, prices, part, scope, onScope, act, pending, setPending }) {
  const [all, setAll] = useState(false)
  const given = Object.fromEntries(design.assignments.map((a) => [a.region_id, a]))
  const group = project.regions.filter((r) => r.type === part.type)
  const regions = scope === 'all' ? group : [part]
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

  const suits = (m) => m.suitable_for.includes(part.type)
  const list = materials.filter((m) => fits(m, part.type)).sort((a, b) => suits(b) - suits(a))
  const short = list.slice(0, 6)
  if (material && !short.includes(material)) short.splice(5, 1, material)

  const size = prices && ids.reduce((sum, id) => sum + (prices.measures[id]?.[railing ? 'length' : 'area'] ?? 0), 0)
  const words = scope === 'all' ? `these ${group.length} ${many}` : `this ${one}`
  const tiles = (items, detail) => items.map((m) => <Tile key={m.id} material={m} price={priceOf(m)} on={isOn(m)} detail={detail} onPick={() => { setAll(false); if (!isOn(m)) apply(m.id) }} />)

  return (
    <>
      <div>
        <h2 className="break-words">{scope === 'all' ? `All ${group.length} ${many}` : part.name}</h2>
        <p className="nums mt-1.5 text-muted">{size ? `${num(size)} ${railing ? 'running ft' : 'sq ft'}. ` : ''}Prices are for {words}.</p>
      </div>
      {group.length > 1 && (
        <Choice label="What to change" value={scope} onChange={onScope} options={[{ value: 'one', label: `This ${one}` }, { value: 'all', label: `All ${group.length} ${many}` }]} />
      )}
      <div className="grid grid-cols-2 gap-x-3 gap-y-4 max-lg:sm:grid-cols-3">{tiles(short)}</div>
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
        {material && !pending && <button type="button" onClick={clear} className="underlined h-11 hover:text-ink">Leave {scope === 'all' ? 'them' : 'it'} as {scope === 'all' ? 'they are' : 'it is'}</button>}
      </div>
      {all && (
        <Modal wide title={`Materials for ${words}`} onClose={() => setAll(false)}>
          <div className="grid grid-cols-2 gap-x-4 gap-y-6 sm:grid-cols-4">{tiles(list, true)}</div>
          <p className="mt-6 text-sm text-muted">Material and labour together, at sample rates. You can type your contractor&apos;s rates on the Cost step.</p>
        </Modal>
      )}
    </>
  )
}
