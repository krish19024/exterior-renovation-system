import { FolderOpen, Plus, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { useApp } from '../App.jsx'
import BeforeAfter from '../components/BeforeAfter.jsx'
import { Badge, Button, Field, IconButton, Loading, Modal, Notice, useToast } from '../components/ui.jsx'
import { api } from '../services/api.js'
import { date, inr, STEPS } from '../services/format.js'

const INSTRUCTIONS = [
  ['Upload a photo', 'A clear, straight view of the front of your house.'],
  ['Mark the sections', 'AI finds walls and windows. You correct them.'],
  ['Choose materials', 'Try paint, stone, tiles, panels and railings.'],
  ['Get the numbers', 'Areas, quantities and costs in one PDF for your contractor.'],
]

function NewProject({ onClose }) {
  const navigate = useNavigate()
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    setBusy(true)
    try {
      const p = await api.createProject({ name: f.get('name'), storeys: Number(f.get('storeys')), notes: f.get('notes') })
      navigate(`/projects/${p.id}/photo`)
    } catch (err) {
      toast.bad(err)
      setBusy(false)
    }
  }
  return (
    <Modal title="New project" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Project name"><input name="name" required maxLength={80} placeholder="Parents' house, front side" className="field w-full" /></Field>
        <Field label="Floors visible in the photo">
          <select name="storeys" defaultValue="1" className="field w-full">
            {[1, 2, 3, 4].map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
        </Field>
        <Field label="Notes for the report (optional)">
          <textarea name="notes" rows={2} maxLength={2000} className="field h-auto w-full py-2" />
        </Field>
        <Button type="submit" variant="primary" busy={busy} className="w-full">Create project</Button>
      </form>
    </Modal>
  )
}

function ProjectCard({ project, onDelete }) {
  const step = STEPS.find((s) => s.key === project.status)
  return (
    <article className="panel group overflow-hidden">
      <Link to={`/projects/${project.id}/${project.status}`} className="block" aria-label={`Open ${project.name}`}>
        {project.cover_url
          ? <img src={project.cover_url} alt="" loading="lazy" className="aspect-[3/2] w-full object-cover" />
          : <div className="flex aspect-[3/2] items-center justify-center bg-brand-soft text-brand">No photo yet</div>}
      </Link>
      <div className="p-4">
        <div className="flex items-start justify-between gap-2">
          <h3 className="min-w-0 truncate text-base">{project.name}</h3>
          <Badge tone={project.status === 'report' ? 'good' : 'plain'}>{project.status === 'report' ? 'Estimate ready' : `Next: ${step.label}`}</Badge>
        </div>
        <p className="mt-1 text-sm text-muted">Created {date(project.created_at)}</p>
        <p className="mt-2 font-semibold tabular-nums">{project.grand_total ? inr(project.grand_total) : <span className="font-normal text-muted">No estimate yet</span>}</p>
        <div className="mt-3 flex items-center justify-between">
          <Link to={`/projects/${project.id}/${project.status}`} className="inline-flex h-9 items-center gap-2 rounded-md border border-[#aeb9b6] px-3 text-sm font-semibold hover:border-brand hover:bg-brand-soft">
            <FolderOpen size={16} aria-hidden /> Open and edit
          </Link>
          <IconButton icon={Trash2} label={`Delete ${project.name}`} onClick={onDelete} className="text-muted" />
        </div>
      </div>
    </article>
  )
}

export default function Dashboard() {
  const { user, openAuth } = useApp()
  const toast = useToast()
  const [projects, setProjects] = useState(null)
  const [error, setError] = useState(null)
  const [creating, setCreating] = useState(false)
  const [removing, setRemoving] = useState(null)

  useEffect(() => { api.projects().then(setProjects).catch((e) => setError(e.message)) }, [])

  const remove = async () => {
    try {
      await api.deleteProject(removing.id)
      setProjects((list) => list.filter((p) => p.id !== removing.id))
      setRemoving(null)
    } catch (e) { toast.bad(e) }
  }

  const list = (
    <section className="mx-auto max-w-[1400px] px-4 py-12 sm:px-6">
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-2xl">Your projects</h2>
        {projects?.length > 0 && <Button variant="primary" icon={Plus} onClick={() => setCreating(true)}>New project</Button>}
      </div>
      {error ? <Notice kind="bad">{error}</Notice> : !projects ? <Loading>Loading projects</Loading> : projects.length === 0 ? (
        <div className="panel px-6 py-10 text-center text-muted">Saved projects appear here. Start with one photo of your house.</div>
      ) : (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {projects.map((p) => <ProjectCard key={p.id} project={p} onDelete={() => setRemoving(p)} />)}
        </div>
      )}
      {user.guest && projects?.length > 0 && (
        <Notice className="mt-6" action={<Button size="sm" variant="ghost" className="-my-1.5" onClick={() => openAuth('register')}>Create an account</Button>}>
          These projects are saved for this browser only. An account lets you open them anywhere.
        </Notice>
      )}
    </section>
  )

  return (
    <main>
      <section className="bg-brand text-white">
        <div className="mx-auto grid max-w-[1400px] items-center gap-8 px-4 py-10 sm:px-6 lg:grid-cols-[5fr_7fr] lg:gap-14 lg:py-14">
          <div>
            <h1 className="text-4xl sm:text-5xl">See your house renovated before the work begins</h1>
            <p className="mt-5 max-w-[46ch] text-lg text-[#d5e6e2]">Try materials on a photo of your own house. Then see how much you need and what it could cost.</p>
            <button type="button" onClick={() => setCreating(true)} className="mt-7 inline-flex h-13 items-center gap-2 rounded-md bg-sun px-6 text-lg font-bold text-ink hover:bg-[#ffc44f] focus-visible:outline-white">
              <Plus size={20} aria-hidden /> Create new project
            </button>
          </div>
          <figure>
            <BeforeAfter before="/demo-before.jpg?v=2" after="/demo-after.jpg?v=2" ratio="4 / 3" start={42} alt="sample house in Gujarat" />
            <figcaption className="mt-2 text-sm text-[#b9d3cd]">
              Made with this app. Photo:{' '}
              <a className="underline" href="https://commons.wikimedia.org/wiki/File:Dharusan,_Gujarat_384285,_India_-_panoramio.jpg">amrut joshi</a>,{' '}
              <a className="underline" href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</a>, edited.
            </figcaption>
          </figure>
        </div>
      </section>
      {projects?.length > 0 && list}
      <section className={projects?.length > 0 ? 'border-t border-line' : ''}>
        <ol className="mx-auto grid max-w-[1400px] gap-x-8 gap-y-6 px-4 pt-12 sm:grid-cols-2 sm:px-6 lg:grid-cols-4">
          {INSTRUCTIONS.map(([title, text], i) => (
            <li key={title} className="flex gap-3">
              <span className="text-3xl leading-none font-bold text-brand tabular-nums">{i + 1}</span>
              <div><h2 className="text-lg">{title}</h2><p className="mt-1 text-muted">{text}</p></div>
            </li>
          ))}
        </ol>
        <p className="mx-auto max-w-[1400px] px-4 pt-6 pb-12 text-sm text-muted sm:px-6">Previews and costs are approximate and for planning only. They are not a contractor quotation.</p>
      </section>
      {!projects?.length && list}

      {creating && <NewProject onClose={() => setCreating(false)} />}
      {removing && (
        <Modal title={`Delete ${removing.name}?`} onClose={() => setRemoving(null)}>
          <p>The photo, sections, designs, estimates and reports are deleted. This cannot be undone.</p>
          <div className="mt-5 flex gap-2">
            <Button variant="danger" onClick={remove}>Delete project</Button>
            <Button onClick={() => setRemoving(null)}>Keep it</Button>
          </div>
        </Modal>
      )}
    </main>
  )
}
