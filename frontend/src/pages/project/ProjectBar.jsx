import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { useApp } from '../../App.jsx'
import { Button, Field, Modal, useToast } from '../../components/ui.jsx'
import { api } from '../../services/api.js'
import { STEPS } from '../../services/format.js'

function Rename({ project, act, onClose }) {
  const { refresh } = useApp()
  const navigate = useNavigate()
  const toast = useToast()
  const [name, setName] = useState(project.name)
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(null)

  const save = async (e) => {
    e.preventDefault()
    if (!name.trim()) return
    setBusy('Saving')
    if (name.trim() !== project.name && !await act(() => api.updateProject(project.id, { name: name.trim() }))) { setBusy(null); return }
    onClose()
    refresh().catch(() => {})
  }
  const remove = async () => {
    setBusy('Deleting')
    try {
      await api.deleteProject(project.id)
      await refresh()
      toast.say(`${project.name} was deleted.`)
      navigate('/')
    } catch (e) {
      toast.bad(e)
      setBusy(null)
    }
  }

  if (asking) {
    return (
      <Modal title={`Delete ${project.name}?`} onClose={onClose}>
        <p>The photo, sections, designs and estimates will be gone for good.</p>
        <div className="mt-6 flex gap-2">
          <Button busy={busy} onClick={remove} className="border-bad text-bad hover:border-bad hover:bg-bad-soft">Delete the project</Button>
          <Button variant="quiet" onClick={() => setAsking(false)}>Keep it</Button>
        </div>
      </Modal>
    )
  }
  return (
    <Modal title="Project name" onClose={onClose}>
      <form onSubmit={save}>
        <Field label="Name">{(fid) => <input id={fid} value={name} onChange={(e) => setName(e.target.value)} maxLength={80} required autoFocus className="field" />}</Field>
        <div className="mt-6 flex items-center justify-between gap-2">
          <Button type="submit" variant="primary" busy={busy} disabled={!name.trim()}>Save the name</Button>
          <Button variant="danger" onClick={() => setAsking(true)}>Delete project</Button>
        </div>
      </form>
    </Modal>
  )
}

export default function ProjectBar({ project, index, last, saving, act }) {
  const [renaming, setRenaming] = useState(false)
  const [open, setOpen] = useState(false)
  const to = (s) => `/projects/${project.id}/${s.key}`
  const saved = <span role="status" className="text-[15px] text-muted">{saving ? 'Saving' : 'Saved'}</span>

  return (
    <header className="shrink-0 bg-white lg:border-b lg:border-line">
      <div className="flex h-15 items-center gap-3 px-4 sm:px-6">
        <Link to="/" aria-label="Your projects" className="shrink-0"><img src="/favicon.svg" alt="" className="size-7.5" /></Link>
        <h1 className="min-w-0 truncate text-base leading-normal font-semibold tracking-[-0.01em]">{project.name}</h1>
        <button type="button" onClick={() => setRenaming(true)} className="-mx-1 h-11 shrink-0 rounded-lg px-1 text-sm text-muted hover:text-ink hover:underline">Rename</button>
        <nav aria-label="Steps" className="absolute left-1/2 hidden h-15 -translate-x-1/2 gap-8.5 text-[15px] lg:flex">
          {STEPS.map((s, i) => {
            const look = 'flex items-center border-y-3 border-transparent transition-colors duration-150'
            if (i > last) return <span key={s.key} aria-disabled className={`${look} text-[#767676]`}>{s.label}</span>
            return <Link key={s.key} to={to(s)} aria-current={i === index ? 'step' : undefined} className={`${look} ${i === index ? 'border-b-ink font-semibold' : 'text-muted hover:text-ink'}`}>{s.label}</Link>
          })}
        </nav>
        <span className="ml-auto max-lg:hidden">{saved}</span>
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="ml-auto h-11 shrink-0 text-sm text-muted lg:hidden">Step {index + 1} of {STEPS.length}</button>
      </div>
      <nav aria-label="Steps" className="px-4 pb-2.5 sm:px-6 lg:hidden">
        <div className="grid grid-cols-5 gap-1" aria-hidden>
          {STEPS.map((s, i) => <i key={s.key} className={`h-1 rounded-full transition-colors duration-300 ${i <= index ? 'bg-ink' : 'bg-[#dcdcdc]'}`} />)}
        </div>
        {open && (
          <div className="appear mt-1 grid grid-cols-5 text-center text-sm">
            {STEPS.map((s, i) => (i > last
              ? <span key={s.key} aria-disabled className="py-3 text-[#767676]">{s.label}</span>
              : <Link key={s.key} to={to(s)} onClick={() => setOpen(false)} aria-current={i === index ? 'step' : undefined} className={`py-3 ${i === index ? 'font-semibold' : ''}`}>{s.label}</Link>))}
          </div>
        )}
      </nav>
      {renaming && <Rename project={project} act={act} onClose={() => setRenaming(false)} />}
    </header>
  )
}
