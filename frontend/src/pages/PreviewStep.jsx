import { Columns2, RefreshCw, Sparkles, SquareSplitHorizontal } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { useApp } from '../App.jsx'
import BeforeAfter from '../components/BeforeAfter.jsx'
import DesignTabs from '../components/DesignTabs.jsx'
import { Button, Notice } from '../components/ui.jsx'
import { api } from '../services/api.js'
import { inr } from '../services/format.js'

export default function PreviewStep({ project, act }) {
  const { caps } = useApp()
  const [view, setView] = useState('slider')
  const [busy, setBusy] = useState(null)
  const design = project.designs.find((d) => d.id === project.active_design_id)
  const names = Object.fromEntries(project.regions.map((r) => [r.id, r]))
  const { width, height, url } = project.image
  const tried = useRef(new Set())

  const render = async (mode) => {
    setBusy(mode)
    await act(() => api.redesign(project.id, design.id, mode))
    setBusy(null)
  }

  // The material preview is quick, so keep it up to date without asking. AI versions are never made automatically
  const needed = design.assignments.length > 0 && (!design.image_url || (design.stale && design.shown === 'overlay'))
  const attempt = `${design.id}:${design.image_url}`
  useEffect(() => {
    if (needed && !busy && !tried.current.has(attempt)) {
      tried.current.add(attempt)
      render('overlay')
    }
  })

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <DesignTabs project={project} act={act} />
        <div role="group" aria-label="Comparison view" className="flex rounded-lg border border-line bg-white p-1">
          {[['slider', 'Slider', SquareSplitHorizontal], ['side', 'Side by side', Columns2]].map(([k, label, Icon]) => (
            <button key={k} type="button" aria-pressed={view === k} onClick={() => setView(k)} className={`flex h-9 items-center gap-2 rounded-md px-3 text-sm font-semibold ${view === k ? 'bg-brand text-white' : 'hover:bg-brand-soft'}`}><Icon size={16} aria-hidden />{label}</button>
          ))}
        </div>
      </div>
      <div className="grid items-start gap-6 lg:grid-cols-[1fr_320px]">
        <section className="min-w-0">
          <div className="relative mx-auto" style={view === 'slider' || !design.image_url ? { maxWidth: `calc(max(340px, 100vh - 330px) * ${width / height})` } : undefined}>
          {!design.image_url ? (
            <img src={url} alt="Your house" className="w-full rounded-lg" />
          ) : view === 'slider' ? (
            <BeforeAfter key={design.id} before={url} after={design.image_url} ratio={`${width} / ${height}`} />
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {[['Before', url], ['After', design.image_url]].map(([t, src]) => <figure key={t}><img src={src} alt={`${t} renovation`} className="w-full rounded-lg" /><figcaption className="mt-1.5 text-sm font-medium">{t}</figcaption></figure>)}
            </div>
          )}
          {busy && (
            <div role="status" className="absolute inset-0 flex items-center justify-center rounded-lg bg-ink/45">
              <span className="max-w-72 rounded-lg bg-white px-5 py-3 text-center font-medium shadow-lg">{busy === 'ai' ? 'Creating the AI version. This can take up to three minutes.' : 'Applying materials to your photo'}</span>
            </div>
          )}
          </div>
          <p className="mt-2 text-sm text-muted">
            Conceptual preview, not a construction drawing. {design.shown === 'ai' ? 'AI-generated inside the marked sections. Everything else is your original photo.' : 'Materials are laid over your photo, keeping its light and shadows.'}
          </p>
        </section>
        <aside className="space-y-4">
          {design.assignments.length === 0 && <Notice kind="warn">This design has no materials yet. Go back to choose some.</Notice>}
          {design.stale && !busy && <Notice kind="warn">Materials or sections changed after this picture was made.</Notice>}
          <div>
            <h2 className="mb-2 text-lg">{design.name}</h2>
            <ul className="panel divide-y divide-line">
              {design.assignments.map((a) => (
                <li key={a.id} className="flex items-center gap-3 px-3 py-2.5">
                  <span className="size-8 shrink-0 rounded border border-ink/20" style={{ background: a.color }} />
                  <span className="min-w-0"><span className="block truncate text-sm text-muted">{names[a.region_id]?.name}</span><span className="block font-medium">{a.material_name}</span></span>
                </li>
              ))}
            </ul>
          </div>
          <div className="flex flex-wrap gap-2">
            {(design.stale || !design.image_url) && <Button icon={RefreshCw} busy={busy === 'overlay'} disabled={!design.assignments.length || Boolean(busy)} onClick={() => render('overlay')}>Update preview</Button>}
            {caps.ai_redesign && <Button icon={Sparkles} busy={busy === 'ai'} disabled={!design.assignments.length || Boolean(busy)} onClick={() => render('ai')}>{design.has_ai ? 'Regenerate AI version' : 'Generate AI version'}</Button>}
          </div>
          {design.has_ai && (
            <div role="group" aria-label="Picture type" className="flex gap-2">
              {[['overlay', 'Material overlay'], ['ai', 'AI version']].map(([k, t]) => <Button key={k} size="sm" variant={design.shown === k ? 'primary' : 'secondary'} aria-pressed={design.shown === k} onClick={() => act(() => api.updateDesign(project.id, design.id, { shown: k }))}>{t}</Button>)}
            </div>
          )}
          <p className="text-sm text-muted">{caps.ai_redesign ? 'The AI version sends your photo to an outside image service.' : 'A photorealistic AI version is available when the server has an image service key.'}</p>
        </aside>
      </div>

      {project.designs.length > 1 && (
        <section className="border-t border-line pt-6">
          <h2 className="mb-3 text-xl">Compare your designs</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {project.designs.map((d) => (
              <button key={d.id} type="button" aria-pressed={d.id === design.id} onClick={() => act(() => api.updateProject(project.id, { active_design_id: d.id }))} className={`panel overflow-hidden text-left ${d.id === design.id ? 'ring-2 ring-brand' : 'hover:border-brand'}`}>
                <img src={d.image_url ?? url} alt="" className="aspect-[3/2] w-full object-cover" />
                <span className="flex items-center justify-between gap-2 px-3 py-2.5"><span className="truncate font-semibold">{d.name}</span><span className="text-sm text-muted tabular-nums">{d.grand_total ? inr(d.grand_total) : d.image_url ? 'No estimate' : 'Not rendered'}</span></span>
              </button>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
