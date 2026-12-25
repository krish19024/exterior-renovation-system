import { Plus, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { useApp } from '../App.jsx'
import BeforeAfter from '../components/BeforeAfter.jsx'
import ProjectForm from '../components/ProjectForm.jsx'
import { Badge, Button, IconButton, Loading, Modal, Notice, useToast } from '../components/ui.jsx'
import { api } from '../services/api.js'
import { date, inr, STEPS } from '../services/format.js'

const INSTRUCTIONS = [
  ['Upload a photo', 'A clear, straight view of the front of your house.'],
  ['Mark the sections', 'AI finds walls and windows. You correct them.'],
  ['Choose materials', 'Try paint, stone, tiles, panels and railings.'],
  ['Get the numbers', 'Areas, quantities and costs in one PDF for your contractor.'],
]

function ProjectCard({ project, onDelete }) {
  const step = STEPS.find((s) => s.key === project.status)
  const to = `/projects/${project.id}/${project.status}`
  return (
    <article className="group min-w-0">
      <Link to={to} className="block overflow-hidden rounded-2xl bg-canvas" aria-label={`Open ${project.name}`}>
        {project.cover_url
          ? <img src={project.cover_url} alt="" loading="lazy" className="aspect-[4/3] w-full object-cover transition-transform duration-500 group-hover:scale-[1.03]" />
          : <div className="flex aspect-[4/3] items-center justify-center text-muted">No photo yet</div>}
      </Link>
      <div className="mt-4 flex items-center justify-between gap-3">
        <h3 className="min-w-0 truncate text-xl">{project.name}</h3>
        <p className="shrink-0 text-xl font-semibold tabular-nums">{project.grand_total ? inr(project.grand_total) : ''}</p>
      </div>
      <div className="mt-1.5 flex items-center gap-3 text-sm text-muted">
        <Badge tone={project.status === 'report' ? 'good' : 'plain'}>{project.status === 'report' ? 'Estimate ready' : `Next: ${step.label}`}</Badge>
        <span className="mr-auto whitespace-nowrap"><span className="max-sm:hidden">Created </span>{date(project.created_at)}</span>
        <Link to={to} className="link whitespace-nowrap text-ink">Open and edit</Link>
        <IconButton icon={Trash2} label={`Delete ${project.name}`} onClick={onDelete} className="-mr-2" />
      </div>
    </article>
  )
}

export default function Dashboard() {
  const { user, openAuth } = useApp()
  const toast = useToast()
  const navigate = useNavigate()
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
    <section className="wrap py-20">
      <div className="mb-10 flex flex-wrap items-end justify-between gap-3">
        <h2 className="text-4xl sm:text-5xl">Your projects</h2>
        {projects?.length > 0 && <Button variant="primary" icon={Plus} onClick={() => setCreating(true)}>New project</Button>}
      </div>
      {error ? <Notice kind="bad">{error}</Notice> : !projects ? <Loading>Loading projects</Loading> : projects.length === 0 ? (
        <div className="panel px-6 py-20 text-center text-lg text-muted">Saved projects appear here. Start with one photo of your house.</div>
      ) : (
        <div className="grid gap-x-5 gap-y-12 md:grid-cols-2 xl:grid-cols-3">
          {projects.map((p) => <ProjectCard key={p.id} project={p} onDelete={() => setRemoving(p)} />)}
        </div>
      )}
      {user.guest && projects?.length > 0 && (
        <Notice className="mt-12" action={<Button size="sm" variant="ghost" className="-my-1.5" onClick={() => openAuth('register')}>Create an account</Button>}>
          These projects are saved for this browser only. An account lets you open them anywhere.
        </Notice>
      )}
    </section>
  )

  return (
    <main>
      <section className="bg-canvas pb-2.5">
        <div className="wrap flex flex-col items-center pt-8 pb-10 text-center sm:pt-10">
          <p className="flex items-center gap-3 text-sm">Exterior renovation <span className="rounded-md border border-edge px-2 py-0.5 font-medium">One photo</span> No account needed</p>
          <h1 className="display rise mt-6 max-w-[14ch]">See it before you build it</h1>
          <p className="rise mt-6 max-w-[50ch] text-lg text-balance text-muted [animation-delay:90ms]">Try new materials on a photo of your own house. Then see how much you need and what it could cost.</p>
          <button type="button" onClick={() => setCreating(true)} className="rise mt-7 inline-flex h-13 items-center gap-2 rounded-lg bg-ink px-6 text-base font-semibold text-white transition-colors [animation-delay:160ms] hover:bg-black">
            <Plus size={20} aria-hidden /> Create new project
          </button>
        </div>
        <figure className="px-2.5">
          <BeforeAfter before="/demo-before.jpg?v=3" after="/demo-after.jpg?v=3" className="aspect-[4/3] md:aspect-[16/9]" start={42} grip="34%" alt="sample house in Gujarat" />
          <figcaption className="px-1 pt-2 text-right text-xs text-muted">
            Made with this app. Photo:{' '}
            <a className="underline" href="https://commons.wikimedia.org/wiki/File:Dharusan,_Gujarat_384285,_India_-_panoramio.jpg">amrut joshi</a>,{' '}
            <a className="underline" href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</a>, edited.
          </figcaption>
        </figure>
      </section>
      {projects?.length > 0 && list}
      <section className="bg-ink text-white">
        <div className="wrap py-20">
          <h2 className="max-w-[16ch] text-4xl sm:text-6xl">From a photo to a cost</h2>
          <ol className="mt-14 grid gap-x-8 gap-y-10 sm:grid-cols-2 lg:grid-cols-4">
            {INSTRUCTIONS.map(([title, text], i) => (
              <li key={title} className="border-t border-white/30 pt-4">
                <span className="text-sm text-white/70 tabular-nums">{i + 1}</span>
                <h3 className="mt-6 text-2xl">{title}</h3><p className="mt-2 text-white/75">{text}</p>
              </li>
            ))}
          </ol>
          <p className="mt-14 text-sm text-white/70">Previews and costs are approximate and for planning only. They are not a contractor quotation.</p>
        </div>
      </section>
      {!projects?.length && list}

      {creating && (
        <ProjectForm
          title="New project" action="Create project" onClose={() => setCreating(false)}
          onSubmit={async (body) => navigate(`/projects/${(await api.createProject(body)).id}/photo`)}
        />
      )}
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
