import { Ellipsis, Plus } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { Button, Field, IconButton, Modal } from '../../components/ui.jsx'
import { api } from '../../services/api.js'

function Manage({ project, design, act, onClose }) {
  const [name, setName] = useState(design.name)
  const [asking, setAsking] = useState(false)
  if (asking) {
    return (
      <Modal title={`Delete ${design.name}?`} onClose={onClose}>
        <p>Its materials, picture and cost go with it. Your other designs stay as they are.</p>
        <div className="mt-6 flex gap-2">
          <Button className="border-bad text-bad hover:border-bad hover:bg-bad-soft" onClick={async () => { if (await act(() => api.deleteDesign(project.id, design.id))) onClose() }}>Delete the design</Button>
          <Button variant="quiet" onClick={() => setAsking(false)}>Keep it</Button>
        </div>
      </Modal>
    )
  }
  return (
    <Modal title="Design name" onClose={onClose}>
      <form onSubmit={async (e) => { e.preventDefault(); if (await act(() => api.updateDesign(project.id, design.id, { name: name.trim() }))) onClose() }}>
        <Field label="Name">{(id) => <input id={id} value={name} onChange={(e) => setName(e.target.value)} required maxLength={80} autoFocus className="field" />}</Field>
        <div className="mt-6 flex items-center justify-between gap-2">
          <Button type="submit" variant="primary" disabled={!name.trim()}>Save the name</Button>
          {project.designs.length > 1 && <Button variant="danger" onClick={() => setAsking(true)}>Delete design</Button>}
        </div>
      </form>
    </Modal>
  )
}

/** Switch between saved designs. The plus copies the open one, so trying an idea never costs the last one. */
export default function DesignTabs({ project, design, act }) {
  const [managing, setManaging] = useState(false)
  const active = useRef(null)
  useEffect(() => { active.current?.scrollIntoView({ block: 'nearest', inline: 'nearest' }) }, [design.id])
  return (
    <div className="flex items-center rounded-[10px] border border-[#d9d9d6] p-[3px]">
      <div role="radiogroup" aria-label="Designs" className="no-bar flex min-w-0 flex-1 overflow-x-auto rounded-[7px]">
        {project.designs.map((d) => {
          const on = d.id === design.id
          return (
            <button
              key={d.id} ref={on ? active : undefined} type="button" role="radio" aria-checked={on} title={d.name}
              onClick={() => !on && act(() => api.updateProject(project.id, { active_design_id: d.id }))}
              className="h-9.5 max-w-44 flex-1 shrink-0 truncate rounded-[7px] px-3 text-[15px] font-medium transition-colors duration-150 hover:bg-wash aria-checked:bg-ink aria-checked:text-white"
            >
              {d.name}
            </button>
          )
        })}
      </div>
      <IconButton icon={Ellipsis} label={`Rename or delete ${design.name}`} onClick={() => setManaging(true)} className="h-9.5 w-9.5 rounded-[7px]" />
      <IconButton icon={Plus} label="Copy into a new design" onClick={() => act(() => api.createDesign(project.id, { copy_from: design.id }))} className="h-9.5 w-9.5 rounded-[7px]" />
      {managing && <Manage project={project} design={design} act={act} onClose={() => setManaging(false)} />}
    </div>
  )
}
