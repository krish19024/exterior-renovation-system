import { Eye } from 'lucide-react'
import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'

import { useApp } from '../../App.jsx'
import BeforeAfter from '../../components/BeforeAfter.jsx'
import { LabelAt, Outlines, Picture, StageTag } from '../../components/PhotoStage.jsx'
import { Button, buttonClass, Choice, Notice, useToast } from '../../components/ui.jsx'
import Workspace from '../../components/Workspace.jsx'
import { api } from '../../services/api.js'
import { inr, isOpening } from '../../services/format.js'
import { useMaterials } from '../../services/materials.js'
import { Answer, AnswerActions, AskBar, Looks } from './Assistant.jsx'
import DesignTabs from './DesignTabs.jsx'
import MaterialPanel from './MaterialPanel.jsx'

const VIEWS = [
  { value: 'photo', label: 'Photo' },
  { value: 'slider', label: 'Slider' },
  { value: 'both', label: <><span className="max-sm:hidden">Side by side</span><span className="sm:hidden">Both</span></> },
  { value: '3d', label: '3D' },
]

const House3D = lazy(() => import('../../components/House3D.jsx'))

/** Shows the photo without the design for as long as it is pressed. */
function HoldToSee({ on, onChange }) {
  const key = (down) => (e) => { if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); onChange(down) } }
  return (
    <button
      type="button" aria-pressed={on} className={`${buttonClass('onPhoto')} touch-none select-none max-sm:px-3`}
      onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); onChange(true) }} onPointerUp={() => onChange(false)} onPointerCancel={() => onChange(false)}
      onKeyDown={key(true)} onKeyUp={key(false)} onBlur={() => onChange(false)} onContextMenu={(e) => e.preventDefault()}
    >
      <Eye size={19} strokeWidth={1.8} aria-hidden /><span><span className="max-xl:hidden">Hold to see before</span><span className="xl:hidden">Before</span></span>
    </button>
  )
}

export default function DesignStep({ project, design, act, go }) {
  const { caps } = useApp()
  const toast = useToast()
  const { pathname, state: arrived } = useLocation()
  const navigate = useNavigate()
  const { list: materials, error } = useMaterials()
  const surfaces = useMemo(() => project.regions.filter((r) => !isOpening(r.type)), [project.regions])
  const given = useMemo(() => Object.fromEntries(design.assignments.map((a) => [a.region_id, a])), [design.assignments])
  const [picked, setPicked] = useState(null) // the part whose materials are open
  const [wide, setWide] = useState(null) // 'one' | 'all', until the user decides: all when they look alike now
  const [several, setSeveral] = useState(null) // ids, while parts are chosen one by one
  const [hover, setHover] = useState(null)
  const [before, setBefore] = useState(false)
  const [view, setView] = useState('photo')
  const [prices, setPrices] = useState(null)
  const [pending, setPending] = useState(null) // a choice that is being saved, shown at once
  const [rendering, setRendering] = useState(null)
  const [thinking, setThinking] = useState(false)
  const [refusal, setRefusal] = useState(null)
  const [answer, setAnswer] = useState(null) // the open suggestion: { ...answer, back }

  const empty = design.assignments.length === 0
  const part = surfaces.find((r) => r.id === picked) ?? (empty ? null : surfaces.find((r) => !given[r.id]) ?? surfaces.find((r) => r.type === 'pillar') ?? surfaces[0])
  const group = part ? surfaces.filter((r) => r.type === part.type) : []
  const scope = several ? 'some' : group.length < 2 ? 'one' : wide ?? (group.every((r) => given[r.id]?.material_id === given[part.id]?.material_id && given[r.id]?.color === given[part.id]?.color) ? 'all' : 'one')
  const active = new Set(answer || view !== 'photo' ? [] : several ? several : scope === 'all' ? group.map((r) => r.id) : part ? [part.id] : [])
  const open = (id) => { setPicked(id); setWide(null); setSeveral(null) }
  /** Add a part to the chosen ones or take it out. Railings take other materials than walls, so those two never mix. */
  const toggle = (r) => {
    const now = several ?? (part ? [part.id] : [])
    if (part && (r.type === 'railing') !== (part.type === 'railing')) { open(r.id); return }
    const next = now.includes(r.id) ? now.filter((id) => id !== r.id) : [...now, r.id]
    if (!next.length) return
    setSeveral(next)
    if (!next.includes(part?.id)) setPicked(next[0])
  }
  const choose = (r, more) => { if (several || more) toggle(r); else open(r.id) }

  // Prices follow every change of material, rate, section or size
  const key = JSON.stringify([design.id, design.assignments, project.regions, project.calibration, project.storeys])
  useEffect(() => {
    let live = true
    api.prices(project.id, design.id).then((p) => live && setPrices(p)).catch((e) => live && toast.bad(e))
    return () => { live = false }
  }, [project.id, design.id, key, toast])

  // The picture keeps itself up to date. A photorealistic version is only ever made when asked for
  const look = JSON.stringify([design.id, design.image_url, design.assignments.map((a) => [a.region_id, a.material_id, a.color])])
  const needed = !empty && !rendering && !thinking && (!design.image_url || (design.stale && design.shown === 'overlay'))
  const tried = useRef(null)
  const render = useCallback(async (mode) => {
    setRendering(mode)
    await act(() => api.redesign(project.id, design.id, mode))
    setRendering(null)
  }, [act, project.id, design.id])
  useEffect(() => {
    if (!needed || tried.current === look) return
    tried.current = look
    render('overlay')
  }, [needed, look, render])

  const ask = useCallback(async (message) => {
    setThinking(true)
    setRefusal(null)
    const back = answer?.back ?? { id: design.id, name: design.name, empty }
    const reply = await act(async () => {
      try {
        // Filling an empty design or changing the open suggestion; anything else becomes a design of its own
        return await api.ask(project.id, { message, design_id: design.id, previous: answer?.brief, replace: Boolean(answer) || empty })
      } catch (e) {
        if (e.status !== 422 && e.status !== 409) throw e
        setRefusal(e.message)
        return {}
      }
    })
    if (reply?.answer) { setAnswer({ ...reply.answer, back }); setView('photo') }
    setThinking(false)
  }, [act, answer, design.id, design.name, empty, project.id])

  // A request typed on the first page comes along with the visit, not in the address: a link must not start anything
  const request = arrived?.ask
  const asked = useRef(false)
  useEffect(() => {
    if (!request || asked.current) return
    asked.current = true
    navigate(pathname, { replace: true })
    ask(request)
  }, [request, ask, navigate, pathname])

  const undo = () => act(async () => {
    const { back } = answer
    setAnswer(null)
    if (back.empty) await api.createDesign(project.id, { name: back.name })
    else await api.updateProject(project.id, { active_design_id: back.id })
    return api.deleteDesign(project.id, answer.design_id)
  })

  const { image } = project
  const comparing = !empty && (view === 'slider' || view === 'both') // needs a design to compare with
  const picture = empty ? image.url : design.image_url ?? image.url
  const named = hover ?? null
  const busy = thinking ? 'Working out your design' : rendering === 'ai' ? 'Making the photorealistic version. This can take three minutes.' : rendering || pending ? 'Updating the picture' : null

  const stage = (
    <>
      {view === '3d' ? (
        <Suspense fallback={<StageTag>Opening the 3D view</StageTag>}>
          <House3D before={image.url} after={picture} depth={api.depthUrl(project.id, image.url, project.regions)} ratio={image.width / image.height} showBefore={before} onFail={(text) => { setView('photo'); toast.bad(text) }} />
        </Suspense>
      ) : comparing && view === 'slider' ? (
        <div className="frame"><BeforeAfter key={design.id} before={image.url} after={picture} /></div>
      ) : comparing ? (
        <div className="absolute inset-x-3 inset-y-16 grid grid-cols-2 gap-2 lg:inset-x-6 lg:inset-y-20 lg:gap-4">
          {[['Today', image.url], [design.name, picture]].map(([title, src], i) => (
            <figure key={i} className="flex min-h-0 min-w-0 flex-col justify-center">
              <img src={src} alt={i ? `Your house with ${title}` : 'Your house today'} className="min-h-0 w-full object-contain" />
              <figcaption className="mt-2 truncate text-center text-[15px] font-medium">{title}</figcaption>
            </figure>
          ))}
        </div>
      ) : (
        <div className="frame">
          <Picture src={picture} alt={empty ? 'Your house' : `Your house with ${design.name}`} />
          {before && <img src={image.url} alt="Your house before" className="absolute inset-0 size-full" />}
          <Outlines
            image={image} regions={surfaces} className={before ? 'opacity-0' : ''} onHover={setHover} onPick={(r, more) => { if (!answer) choose(r, more) }}
            look={(r) => {
              if (pending?.ids.includes(r.id)) return { fill: pending.color, fillOpacity: 0.5, stroke: '#fff083', strokeWidth: 3 }
              if (active.has(r.id)) return { stroke: '#fff083', strokeWidth: 3 }
              return hover?.id === r.id ? { stroke: '#ffffff', strokeWidth: 2.5, fill: '#ffffff', fillOpacity: 0.16 } : null
            }}
          />
          {named && !before && <LabelAt image={image} polygon={named.polygon}>{named.name}</LabelAt>}
        </div>
      )}
      {busy && <StageTag className="max-sm:top-17">{busy}</StageTag>}
      <div className="absolute top-3 right-3 lg:top-6 lg:right-6">
        <Choice label="View" value={view} onChange={setView} options={empty ? VIEWS.filter((v) => v.value === 'photo' || v.value === '3d') : VIEWS} className="border-0 *:flex-none" />
      </div>
      <div className="pointer-events-none absolute inset-x-3 bottom-3 flex items-end justify-between gap-3 *:pointer-events-auto lg:inset-x-6 lg:bottom-6">
        {empty || comparing ? comparing && view === 'slider' ? <span className="tag">Left: today</span> : <span /> : <HoldToSee on={before} onChange={setBefore} />}
        <AskBar className="mx-auto max-w-lg flex-1 max-lg:hidden" onAsk={ask} thinking={thinking} refusal={refusal} open={Boolean(answer)} onType={() => setRefusal(null)} />
        {project.designs.length > 1 ? <button type="button" className={buttonClass('onPhoto')} onClick={() => go('compare')}>Compare<span className="max-xl:hidden -ml-1.5">designs</span></button> : <span />}
      </div>
    </>
  )

  const tools = (
    <div className="space-y-3 border-b border-line px-4 py-3 lg:hidden">
      <AskBar onAsk={ask} thinking={thinking} refusal={refusal} open={Boolean(answer)} onType={() => setRefusal(null)} />
      {!answer && (
        <div role={several ? 'group' : 'radiogroup'} aria-label="Part of the house" className="no-bar -mx-4 flex gap-2 overflow-x-auto px-4">
          {surfaces.map((r) => <button key={r.id} type="button" role={several ? 'checkbox' : 'radio'} aria-checked={several ? several.includes(r.id) : part?.id === r.id} onClick={() => choose(r)} className="h-11 shrink-0 rounded-[10px] border border-edge px-3.5 text-[15px] aria-checked:border-sun aria-checked:bg-sun aria-checked:font-semibold">{r.name}</button>)}
        </div>
      )}
    </div>
  )

  let panel
  if (answer) panel = <Answer answer={answer} name={design.name} onAsk={ask} thinking={thinking} onPart={(id) => setHover(surfaces.find((r) => r.id === id) ?? null)} />
  else if (error) panel = <Notice kind="bad">{error}</Notice>
  else if (!part) panel = <Looks onAsk={ask} thinking={thinking} />
  else if (!materials) panel = <><div className="skeleton h-8 w-2/3" /><div className="grid grid-cols-2 gap-3">{[1, 2, 3, 4, 5, 6].map((n) => <div key={n} className="skeleton h-22" />)}</div></>
  else {
    panel = (
      <MaterialPanel key={part.id} project={project} design={design} materials={materials} prices={prices} part={part} scope={scope} onScope={setWide} several={several} onSeveral={() => { setSeveral(several ? null : [part.id]); setView('photo') }} act={act} pending={pending} setPending={setPending} />
    )
  }

  return (
    <Workspace
      ratio={image.width / image.height} stage={stage} tools={tools}
      action={answer ? <AnswerActions busy={thinking ? 'Working out your design' : null} onKeep={() => { setAnswer(null); toast.say(`${design.name} is saved.`) }} onUndo={undo} /> : (
        <>
          {!empty && <p className="nums flex items-baseline justify-between pb-2.5"><span>Whole design</span><span className="price text-2xl">{prices ? inr(prices.total) : <span className="skeleton inline-block h-6 w-24 align-middle" />}</span></p>}
          <Button variant="primary" disabled={empty} onClick={() => go('cost')}>See the cost</Button>
        </>
      )}
    >
      {!answer && <DesignTabs project={project} design={design} act={act} />}
      {panel}
      {!answer && !empty && caps.ai_redesign && (
        <div className="border-t border-line pt-4">
          {design.has_ai && <Choice label="Picture" value={design.shown} onChange={(shown) => act(() => api.updateDesign(project.id, design.id, { shown }))} options={[{ value: 'overlay', label: 'Materials' }, { value: 'ai', label: 'Photorealistic' }]} className="mb-3" />}
          <Button className="w-full" disabled={Boolean(rendering)} onClick={() => render('ai')}>{design.has_ai ? 'Make it photorealistic again' : 'Make it photorealistic'}</Button>
          <p className="mt-2 text-sm text-muted">Sends this photo to an outside image service.</p>
        </div>
      )}
    </Workspace>
  )
}
