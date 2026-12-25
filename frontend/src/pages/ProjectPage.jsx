import { Check, Pencil } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom'

import ProjectForm from '../components/ProjectForm.jsx'
import { Button, IconButton, Loading, Notice, useToast } from '../components/ui.jsx'
import { api } from '../services/api.js'
import { isOpening, STEPS } from '../services/format.js'
import EstimateStep from './EstimateStep.jsx'
import MaterialsStep from './MaterialsStep.jsx'
import PhotoStep from './PhotoStep.jsx'
import PreviewStep from './PreviewStep.jsx'
import RegionsStep from './RegionsStep.jsx'
import ReportStep from './ReportStep.jsx'

const SCREENS = { photo: PhotoStep, regions: RegionsStep, materials: MaterialsStep, preview: PreviewStep, estimate: EstimateStep, report: ReportStep }

/** Reason the user cannot leave a step yet, or null. */
function blocker(project, step) {
  const design = project.designs.find((d) => d.id === project.active_design_id)
  if (!project.image) return step === 'photo' ? 'Upload a photo to continue' : null
  if (step === 'regions' && !project.regions.some((r) => !isOpening(r.type))) return 'Mark at least one wall or surface'
  if (step === 'materials' && !design.assignments.length) return 'Choose at least one material'
  return null
}

function reachable(project, index) {
  return STEPS.slice(0, index).every((s) => !blocker(project, s.key))
}

export default function ProjectPage() {
  const { id, step } = useParams()
  const navigate = useNavigate()
  const toast = useToast()
  const [project, setProject] = useState(null)
  const [error, setError] = useState(null)
  const [moving, setMoving] = useState(false)
  const [editing, setEditing] = useState(false)
  const queue = useRef(Promise.resolve())
  const nav = useRef(null)
  const ready = Boolean(project)

  // On a phone, bring the current step into view. Only the step bar moves, never the page
  useEffect(() => {
    const here = nav.current?.querySelector('[aria-current]')
    if (here) nav.current.scrollLeft += here.getBoundingClientRect().left - nav.current.getBoundingClientRect().left - (nav.current.clientWidth - here.clientWidth) / 2
  }, [step, ready])

  useEffect(() => {
    let live = true
    api.project(id).then((p) => live && setProject(p)).catch((e) => live && setError(e.message))
    return () => { live = false }
  }, [id])

  /**
   * Run a change that returns the updated project. Changes run one at a time, so a slow reply can never
   * overwrite a newer one. Resolves to the project, or null when it failed (the user has been told).
   */
  const act = useCallback((change) => {
    const run = queue.current.then(async () => {
      try {
        const next = await change()
        if (next?.designs) setProject(next)
        return next ?? true
      } catch (e) {
        toast.bad(e)
        return null
      }
    })
    queue.current = run
    return run
  }, [toast])

  if (error) {
    return (
      <main className="mx-auto max-w-lg px-4 py-24">
        <Notice kind="bad">{error}</Notice>
        <Link to="/" className="mt-4 inline-block font-semibold text-brand underline">Go to your projects</Link>
      </main>
    )
  }
  if (!project || project.id !== id) return <Loading>Opening project</Loading>

  const index = STEPS.findIndex((s) => s.key === step)
  if (index < 0) return <Navigate replace to={`/projects/${id}/${project.status}`} />
  if (!reachable(project, index)) {
    const last = STEPS.findLast((_, i) => reachable(project, i))
    return <Navigate replace to={`/projects/${id}/${last.key}`} />
  }

  const Screen = SCREENS[step]
  const why = blocker(project, step)
  const next = STEPS[index + 1]
  const go = async () => {
    setMoving(true)
    // Leaving the sections step is the user's confirmation of the outlines
    const ok = step === 'regions' && project.regions.some((r) => !r.confirmed) ? await act(() => api.confirmRegions(id)) : true
    setMoving(false)
    if (ok) navigate(`/projects/${id}/${next.key}`)
  }

  return (
    <>
      <div>
        <div className="wrap flex flex-wrap items-center gap-x-8 gap-y-3 pt-4 pb-2">
          <div className="flex max-w-full min-w-0 items-center gap-1">
            <h1 className="min-w-0 truncate text-3xl sm:text-4xl">{project.name}</h1>
            <IconButton icon={Pencil} label="Edit project name, floors and notes" onClick={() => setEditing(true)} className="text-muted" />
          </div>
          <nav ref={nav} aria-label="Project steps" className="flex max-w-full gap-1 overflow-x-auto rounded-xl bg-canvas p-1.5 lg:ml-auto">
            {STEPS.map((s, i) => {
              const open = reachable(project, i)
              const here = i === index
              const done = i < index || (open && i < STEPS.findIndex((x) => x.key === project.status))
              const body = (
                <>
                  <span className={`flex size-6 items-center justify-center rounded-full text-xs font-semibold ${here ? 'bg-sun text-ink' : done ? 'bg-ink text-white' : 'border border-edge'}`}>
                    {done && !here ? <Check size={14} aria-label="Done" /> : i + 1}
                  </span>
                  {s.label}
                </>
              )
              const look = `flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-semibold whitespace-nowrap ${here ? 'bg-ink text-white' : open ? 'hover:bg-white' : ''}`
              return open
                ? <Link key={s.key} to={`/projects/${id}/${s.key}`} aria-current={here ? 'step' : undefined} className={look}>{body}</Link>
                : <span key={s.key} aria-disabled className={`${look} text-[#666666]`}>{body}</span>
            })}
          </nav>
        </div>
      </div>
      <main className="wrap pt-4 pb-32">
        <Screen key={`${id}-${step}-${project.storeys}`} project={project} act={act} setProject={setProject} />
      </main>
      {editing && (
        <ProjectForm
          title="Project details" action="Save details" project={project} onClose={() => setEditing(false)}
          onSubmit={async (body) => {
            const next = await api.updateProject(id, body)
            setProject(next)
            setEditing(false)
          }}
        />
      )}
      <footer className="pointer-events-none fixed inset-x-0 bottom-3 z-40 flex justify-center px-3 sm:bottom-5">
        <div className={`dock pointer-events-auto flex items-center justify-between gap-1.5 rounded-2xl bg-ink/92 p-1.5 shadow-xl backdrop-blur ${index > 0 ? 'max-sm:w-full' : 'max-sm:ml-auto'}`}>
          {index > 0 ? <Button variant="dock" onClick={() => navigate(`/projects/${id}/${STEPS[index - 1].key}`)}>Back</Button> : <span />}
          <div className="flex min-w-0 items-center gap-1.5">
            <span className="truncate px-5 text-sm text-white/80 max-sm:hidden">{why ?? 'Changes are saved automatically'}</span>
            {next
              ? <Button variant="light" disabled={Boolean(why)} busy={moving} onClick={go}>{step === 'regions' ? 'Confirm sections' : `Continue to ${next.label.toLowerCase()}`}</Button>
              : <Button variant="light" onClick={() => navigate('/')}>All projects</Button>}
          </div>
        </div>
      </footer>
    </>
  )
}
