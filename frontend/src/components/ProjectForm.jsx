import { useState } from 'react'

import { Button, Field, Modal, Notice } from './ui.jsx'

/** Name, floors and notes, for a new project or an existing one. */
export default function ProjectForm({ title, action, project, onSubmit, onClose }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const submit = async (e) => {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    setBusy(true)
    setError(null)
    try {
      await onSubmit({ name: f.get('name'), storeys: Number(f.get('storeys')), notes: f.get('notes') })
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }
  return (
    <Modal title={title} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Project name"><input name="name" required maxLength={80} defaultValue={project?.name} placeholder="Parents' house, front side" className="field w-full" /></Field>
        <Field label="Floors visible in the photo">
          <select name="storeys" defaultValue={project?.storeys ?? 1} className="field w-full">
            {[1, 2, 3, 4, 5, 6].map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
        </Field>
        <Field label="Notes for the report (optional)">
          <textarea name="notes" rows={2} maxLength={2000} defaultValue={project?.notes} className="field h-auto w-full py-2" />
        </Field>
        {error && <Notice kind="bad">{error}</Notice>}
        <Button type="submit" variant="primary" busy={busy} className="w-full">{action}</Button>
      </form>
    </Modal>
  )
}
