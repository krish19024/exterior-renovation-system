import { Copy, Pencil, Trash2 } from 'lucide-react'
import { useState } from 'react'

import { api } from '../services/api.js'
import { Button, Field, IconButton, Modal } from './ui.jsx'

/** Switch between saved material combinations. */
export default function DesignTabs({ project, act }) {
  const [renaming, setRenaming] = useState(false)
  const [removing, setRemoving] = useState(false)
  const current = project.designs.find((d) => d.id === project.active_design_id)
  return (
    <div className="flex flex-wrap items-center gap-2">
      <div role="group" aria-label="Design versions" className="flex max-w-full gap-1 overflow-x-auto rounded-lg border border-line bg-white p-1">
        {project.designs.map((d) => (
          <button
            key={d.id} type="button" aria-pressed={d.id === current.id}
            onClick={() => d.id !== current.id && act(() => api.updateProject(project.id, { active_design_id: d.id }))}
            className={`rounded-md px-3 py-1.5 text-sm font-semibold whitespace-nowrap ${d.id === current.id ? 'bg-brand text-white' : 'hover:bg-brand-soft'}`}
          >
            {d.name}
          </button>
        ))}
      </div>
      <Button size="sm" variant="ghost" icon={Copy} onClick={() => act(() => api.createDesign(project.id, { copy_from: current.id }))}>Copy to new design</Button>
      <IconButton icon={Pencil} label={`Rename ${current.name}`} onClick={() => setRenaming(true)} />
      {project.designs.length > 1 && <IconButton icon={Trash2} label={`Delete ${current.name}`} onClick={() => setRemoving(true)} />}
      {renaming && (
        <Modal title="Rename design" onClose={() => setRenaming(false)}>
          <form onSubmit={async (e) => {
            e.preventDefault()
            const name = new FormData(e.currentTarget).get('name')
            if (await act(() => api.updateDesign(project.id, current.id, { name }))) setRenaming(false)
          }}
          >
            <Field label="Design name"><input name="name" defaultValue={current.name} required maxLength={80} className="field w-full" /></Field>
            <Button type="submit" variant="primary" className="mt-4">Save name</Button>
          </form>
        </Modal>
      )}
      {removing && (
        <Modal title={`Delete ${current.name}?`} onClose={() => setRemoving(false)}>
          <p>Its materials, preview and estimate are removed. Other designs stay as they are.</p>
          <div className="mt-5 flex gap-2">
            <Button variant="danger" onClick={async () => { if (await act(() => api.deleteDesign(project.id, current.id))) setRemoving(false) }}>Delete design</Button>
            <Button onClick={() => setRemoving(false)}>Keep it</Button>
          </div>
        </Modal>
      )}
    </div>
  )
}
