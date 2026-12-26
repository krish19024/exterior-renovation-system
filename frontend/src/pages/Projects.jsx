import { Plus, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { useApp } from '../App.jsx'
import SiteHeader from '../components/SiteHeader.jsx'
import { Button, buttonClass, IconButton, Modal, Notice, useToast } from '../components/ui.jsx'
import UploadCover from '../components/UploadCover.jsx'
import { api } from '../services/api.js'
import { date, inr, plural, STEP_OF } from '../services/format.js'
import { useUpload } from '../services/upload.js'

/** What is left to do, said as a sentence about the house. */
function state(p) {
  const step = STEP_OF[p.status]
  const to = `/projects/${p.id}/`
  switch (p.status) {
    case 'photo': return { title: `${p.name} needs a photo`, next: 'Next: add a photo', action: 'Add a photo', to: to + step }
    case 'regions': return { title: `${p.name} has sections to check`, next: p.region_count ? `Next: check ${plural(p.region_count, 'section')}` : 'Next: mark the sections', action: 'Check the sections', to: to + step }
    case 'materials': return { title: `${p.name} is waiting for a look`, next: 'Next: choose materials', action: 'Choose materials', to: to + step }
    case 'report': return { title: `${p.name} is ready to show a contractor`, next: p.grand_total ? inr(p.grand_total) : 'Ready', action: 'Open the report', to: to + step }
    default: return { title: `${p.name} has a new look`, next: 'Next: see the cost', action: 'See the cost', to: `${to}cost` }
  }
}

function DeleteProject({ project, onClose }) {
  const { refresh } = useApp()
  const toast = useToast()
  const [busy, setBusy] = useState(null)
  const remove = async () => {
    setBusy('Deleting')
    try {
      await api.deleteProject(project.id)
      toast.say(`${project.name} was deleted.`)
      onClose()
      await refresh()
    } catch (e) {
      toast.bad(e)
      setBusy(null)
    }
  }
  return (
    <Modal title={`Delete ${project.name}?`} onClose={onClose}>
      <p>The photo, sections, designs and estimates will be gone for good.</p>
      <div className="mt-6 flex gap-2">
        <Button busy={busy} onClick={remove} className="border-bad text-bad hover:border-bad hover:bg-bad-soft">Delete the project</Button>
        <Button variant="quiet" onClick={onClose}>Keep it</Button>
      </div>
    </Modal>
  )
}

export default function Projects() {
  const { user, projects, refresh, openProject } = useApp()
  const upload = useUpload({ onDone: (p) => openProject(`${p.id}/photo`) })
  const [removing, setRemoving] = useState(null)
  const [first, ...rest] = projects
  const now = state(first)

  // Prices and pictures may have changed since this list was read
  useEffect(() => { refresh().catch(() => {}) }, [refresh])

  if (upload.busy) return <UploadCover upload={upload} />
  return (
    <div className="flex min-h-dvh flex-col bg-wash" {...upload.area}>
      <input {...upload.input} />
      <SiteHeader />
      <main className="grid gap-8 px-4 pt-4.5 pb-10 sm:px-6 lg:grid-cols-[minmax(0,min(62.5vw,calc((100dvh-15rem)*1.4)))_minmax(18rem,1fr)] lg:px-10">
        <Link to={`/projects/${first.id}/design`} aria-label={`Open ${first.name}`} className="group block overflow-hidden rounded-[18px] bg-[#e4e3df] lg:self-start">
          {first.cover_url ? <img src={first.cover_url} alt="" className="aspect-4/3 w-full object-cover" /> : <span className="flex aspect-4/3 items-center justify-center text-muted">No photo yet</span>}
        </Link>
        <div className="flex min-w-0 flex-col">
          <h1 className="text-[2.25rem] leading-[1.1] tracking-[-0.045em] break-words xl:text-[2.875rem]">{now.title}</h1>
          {first.grand_total > 0 && (
            <>
              <p className="price nums mt-9 text-[3.25rem]">{inr(first.grand_total)}</p>
              <p className="mt-3 text-muted">{first.design_count > 1 ? `${first.design_name}, one of ${first.design_count} designs. ` : ''}Planning estimate, not a quotation.</p>
            </>
          )}
          <Link to={now.to} className={`${buttonClass('primary')} mt-7`}>{now.action}</Link>
          {first.status === 'report' && <Link to={`/projects/${first.id}/design`} className={`${buttonClass('quiet')} mt-1`}>Keep editing</Link>}
          <p className="mt-2 flex items-center justify-between gap-3 text-[15px] text-muted">
            Created {date(first.created_at)}
            <IconButton icon={Trash2} label={`Delete ${first.name}`} onClick={() => setRemoving(first)} className="hover:bg-white hover:text-bad" />
          </p>
          <ul className="mt-auto divide-y divide-line border-t border-line pt-0 max-lg:mt-10 lg:max-h-[21rem] lg:overflow-y-auto">
            {rest.map((p) => {
              const s = state(p)
              return (
                <li key={p.id} className="flex items-center gap-3.5 py-4">
                  <span className="h-17 w-23 shrink-0 overflow-hidden rounded-[10px] bg-[#e4e3df]">{p.cover_url && <img src={p.cover_url} alt="" loading="lazy" className="size-full object-cover" />}</span>
                  <span className="min-w-0 flex-1"><span className="block truncate font-semibold">{p.name}</span><span className="nums block truncate text-[15px] text-muted">{s.next}</span><span className="block truncate text-sm text-muted">Created {date(p.created_at)}</span></span>
                  <Link to={p.status === 'report' ? `/projects/${p.id}/design` : s.to} aria-label={`${p.status === 'report' ? 'Open' : 'Continue'} ${p.name}`} className={buttonClass()}>{p.status === 'report' ? 'Open' : 'Continue'}</Link>
                  <IconButton icon={Trash2} label={`Delete ${p.name}`} onClick={() => setRemoving(p)} className="-ml-2 text-muted hover:bg-white hover:text-bad" />
                </li>
              )
            })}
            <li className="py-4">
              <button type="button" onClick={upload.choose} className="group flex w-full items-center gap-3.5 text-left">
                <span className="flex h-17 w-23 shrink-0 items-center justify-center rounded-[10px] bg-white transition-colors group-hover:bg-sun"><Plus size={20} aria-hidden /></span>
                <span className="font-semibold group-hover:underline">Add another house</span>
              </button>
            </li>
          </ul>
          {upload.error && <Notice kind="bad" className="mt-2">{upload.error}</Notice>}
        </div>
      </main>
      <p className="mt-auto px-4 pb-8 text-[15px] text-muted sm:px-6 lg:px-10">
        {plural(projects.length, 'project')}. {user.guest ? <>Saved in this browser only. <Link to="/sign-in" state={{ create: true, from: '/' }} className="underlined">Create an account</Link> to open them anywhere.</> : 'Rename a project from its own page.'}
      </p>
      {removing && <DeleteProject project={removing} onClose={() => setRemoving(null)} />}
    </div>
  )
}
