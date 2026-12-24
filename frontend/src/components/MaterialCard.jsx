import { Check } from 'lucide-react'

import { inr, num } from '../services/format.js'
import { Badge, Button } from './ui.jsx'

export function coverageText(m) {
  if (m.calc_type === 'paint') return `${num(m.coverage)} sq ft per litre, ${m.coats} coats`
  if (m.calc_type === 'tile') return `${num(m.tile_width_ft * m.tile_height_ft)} sq ft per tile`
  return m.calc_type === 'length' ? 'Sold by running ft' : 'Sold by sq ft'
}

export default function MaterialCard({ material: m, selected, recommended, onSelect, actions }) {
  return (
    <article className={`flex flex-col overflow-hidden rounded-lg border bg-white ${selected ? 'border-brand ring-2 ring-brand' : 'border-line'}`}>
      <div className="flex gap-3 p-3">
        <img src={m.texture_url} alt={`${m.name} texture`} loading="lazy" className="size-22 shrink-0 rounded-md object-cover" />
        <div className="min-w-0">
          <h3 className="text-[15px]">{m.name}</h3>
          <p className="mt-1 font-semibold tabular-nums">{inr(m.material_rate)} <span className="font-normal text-muted">per {m.rate_unit}</span></p>
          <p className="text-sm text-muted">{coverageText(m)}</p>
        </div>
      </div>
      <div className="flex-1 px-3">
        <p className="text-sm">{m.description}</p>
        {(m.lifespan || m.advice) && (
          <details className="mt-1.5 text-sm">
            <summary className="py-1 font-semibold text-brand">Lifespan and care</summary>
            <dl className="mt-1 space-y-1 text-muted">
              {m.lifespan && <div><dt className="inline font-medium text-ink">Lasts: </dt><dd className="inline">{m.lifespan}</dd></div>}
              {m.maintenance && <div><dt className="inline font-medium text-ink">Care: </dt><dd className="inline">{m.maintenance}</dd></div>}
              {m.advice && <div><dt className="inline font-medium text-ink">Tip: </dt><dd className="inline">{m.advice}</dd></div>}
              <div><dt className="inline font-medium text-ink">Labour: </dt><dd className="inline">{inr(m.labour_rate)} per {m.calc_type === 'length' ? 'running ft' : 'sq ft'}</dd></div>
            </dl>
          </details>
        )}
      </div>
      <div className="mt-2 flex items-center justify-between gap-2 px-3 pb-3">
        <span>{recommended ? <Badge tone="good">Suits this section</Badge> : m.custom && <Badge>Your material</Badge>}</span>
        {onSelect && <Button size="sm" variant={selected ? 'primary' : 'secondary'} icon={selected ? Check : undefined} onClick={onSelect}>{selected ? 'Applied' : 'Apply'}</Button>}
        {actions}
      </div>
    </article>
  )
}
