import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom'

import { useApp } from '../../App.jsx'
import { Notice, useToast } from '../../components/ui.jsx'
import { api } from '../../services/api.js'
import { isOpening, STEP_OF, STEPS } from '../../services/format.js'
import CompareStep from './CompareStep.jsx'
import CostStep from './CostStep.jsx'
import DesignStep from './DesignStep.jsx'
import PhotoStep from './PhotoStep.jsx'
import ProjectBar from './ProjectBar.jsx'
import ReportStep from './ReportStep.jsx'
import SectionsStep from './SectionsStep.jsx'

const SCREENS = { photo: PhotoStep, sections: SectionsStep, design: DesignStep, compare: CompareStep, cost: CostStep, report: ReportStep }

/** How far this project can go: the last step whose needs are met. */
function furthest(project) {
  const design = project.designs.find((d) => d.id === project.active_design_id)
  if (!project.image) return 0
  if (!project.regions.some((r) => !isOpening(r.type))) return 1
  return design.assignments.length ? 4 : 2
}

function Opening() {
  return (
    <div role="status" aria-label="Opening the project" className="flex min-h-dvh flex-col">
      <div className="flex h-15 items-center gap-3 border-b border-line px-6"><span className="skeleton size-7.5" /><span className="skeleton h-4 w-40" /></div>
      <div className="workspace">
        <div className="skeleton rounded-none max-lg:aspect-4/3" />
        <div className="space-y-4 p-6"><div className="skeleton h-8 w-3/4" /><div className="skeleton h-4 w-full" /><div className="skeleton h-4 w-2/3" /></div>
      </div>
    </div>
  )
}

export default function ProjectPage() {
  const { id, step } = useParams()
  const { caps } = useApp()
  const navigate = useNavigate()
  const toast = useToast()
  const [project, setProject] = useState(null)
  const [error, setError] = useState(null)
  const [saving, setSaving] = useState(0)
  const [search, setSearch] = useState(null) // { photo, state: 'busy' | { notes, count } }
  const queue = useRef(Promise.resolve())
  const photo = project?.image?.url
  const finding = search && search.photo === photo ? search.state : null // a new photo starts without a search
  const current = useRef(null)
  useEffect(() => { current.current = photo }, [photo])

  useEffect(() => {
    let live = true
    api.project(id).then((p) => live && setProject(p)).catch((e) => live && setError(e.message))
    return () => { live = false }
  }, [id])

  /**
   * Run a change that returns the updated project. Changes run one at a time, so a slow reply can never
   * overwrite a newer one. Resolves to the reply, or null when it failed (the user has been told).
   */
  const act = useCallback((change, { quiet } = {}) => {
    const run = queue.current.then(async () => {
      if (!quiet) setSaving((n) => n + 1)
      try {
        const next = await change()
        const updated = next?.designs ? next : next?.project
        if (updated) setProject(updated)
        return next ?? true
      } catch (e) {
        toast.bad(e)
        return null
      } finally {
        if (!quiet) setSaving((n) => n - 1)
      }
    })
    queue.current = run
    return run
  }, [toast])

  /** The AI looks for walls, windows and doors. Runs on its own after an upload; the user can keep moving. */
  const findSections = useCallback(async () => {
    const show = (state) => setSearch((s) => (!s || s.photo === photo ? { photo, state } : s))
    setSearch({ photo, state: 'busy' })
    try {
      // Not through act: this takes seconds, and a new name or a wall drawn by hand must not wait for it
      const found = await api.detectRegions(id)
      await act(() => api.project(id), { quiet: true })
      show({ notes: found.notes, count: found.detected })
    } catch (e) {
      if (current.current === photo) toast.bad(e)
      show({ notes: [], count: 0 })
    }
  }, [act, id, photo, toast])

  if (error) {
    return (
      <main className="mx-auto max-w-md px-4 py-24">
        <Notice kind="bad">{error}</Notice>
        <Link to="/" className="underlined mt-5 inline-block font-medium">Go to your projects</Link>
      </main>
    )
  }
  if (!project || project.id !== id) return <Opening />

  const go = (key) => navigate(`/projects/${id}/${key}`)
  const last = furthest(project)
  if (!SCREENS[step]) return <Navigate replace to={`/projects/${id}/${STEP_OF[step] ?? STEP_OF[project.status]}${window.location.search}`} />
  const index = STEPS.findIndex((s) => s.key === (step === 'compare' ? 'design' : step))
  if (index > last) return <Navigate replace to={`/projects/${id}/${STEPS[last].key}`} />

  const Screen = SCREENS[step]
  return (
    <div className="flex min-h-dvh flex-col lg:h-dvh lg:overflow-hidden">
      <ProjectBar project={project} index={index} last={last} saving={saving > 0} act={act} />
      <Screen
        key={`${id}-${step}`} project={project} design={project.designs.find((d) => d.id === project.active_design_id)}
        act={act} go={go} finding={finding} findSections={caps.ai_segmentation ? findSections : null}
      />
    </div>
  )
}
