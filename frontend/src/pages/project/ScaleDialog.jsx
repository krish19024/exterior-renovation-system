import { useState } from 'react'

import { useApp } from '../../App.jsx'
import PhotoCanvas from '../../components/PhotoCanvas.jsx'
import { Button, Choice, Field, Modal, Notice } from '../../components/ui.jsx'
import { api } from '../../services/api.js'

const references = (d) => [
  { label: 'Door height', standard: d.door_height_ft },
  { label: 'Door width', standard: 3 },
  { label: 'Window height', standard: d.window_height_ft },
  { label: 'Front wall width' },
  { label: 'Total building height' },
  { label: 'Something else' },
]

/** One real size sets the scale of the whole photo: a length, or a rectangle when the photo was taken at an angle. */
export default function ScaleDialog({ project, onSaved, onClose }) {
  const { caps } = useApp()
  const options = references(caps.defaults)
  const [mode, setMode] = useState('line')
  const [marks, setMarks] = useState([])
  const [kind, setKind] = useState(options[0].label)
  const [length, setLength] = useState('')
  const [dims, setDims] = useState({ w: '', h: '' })
  const [unknown, setUnknown] = useState(false)
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)
  const line = mode === 'line'
  const need = line ? 2 : 4
  const standard = options.find((o) => o.label === kind)?.standard
  const assumed = line && unknown && Boolean(standard)
  const number = (value, set, rest) => (id) => <input id={id} type="number" inputMode="decimal" min="0.1" max="500" step="any" required value={value} onChange={(e) => set(e.target.value)} className="field nums" {...rest} />

  const save = async (e) => {
    e.preventDefault()
    setBusy('Saving')
    setError(null)
    const points = marks.map((q) => q.map((v) => Math.round(v * 10) / 10))
    const calibration = line
      ? { mode, points, length_ft: assumed ? standard : Number(length), basis: assumed ? 'assumed' : 'known', label: kind }
      : { mode, points, width_ft: Number(dims.w), height_ft: Number(dims.h), basis: 'known', label: 'Marked rectangle' }
    try {
      await api.saveMeasurements(project.id, { calibration })
      onSaved()
    } catch (err) {
      setError(err.message)
      setBusy(null)
    }
  }

  return (
    <Modal wide title="Measure something on the photo" onClose={onClose}>
      <form onSubmit={save} className="grid gap-6 md:grid-cols-[minmax(0,1fr)_15rem]">
        <div className="relative overflow-hidden rounded-[10px] bg-[#ecebe8]" style={{ aspectRatio: `${project.image.width} / ${project.image.height}` }}>
          <PhotoCanvas
            image={project.image} tool={marks.length < need ? 'mark' : 'select'} marks={marks} label="House photo. Mark something you can measure"
            onMark={(i, at) => setMarks((m) => m.map((q, j) => (j === i ? at : q)))} onPoint={(at) => setMarks((m) => [...m, at])}
          />
        </div>
        <div className="space-y-4">
          <Choice label="What to mark" value={mode} onChange={(m) => { setMode(m); setMarks([]) }} options={[{ value: 'line', label: 'A length' }, { value: 'plane', label: 'A rectangle' }]} />
          <p className="text-[15px] text-muted">
            {line ? 'Click both ends of something you can measure, like a door.' : 'For photos taken at an angle. Click the four corners of a window or door.'}
            {' '}<span aria-live="polite" className="font-medium text-ink">{marks.length} of {need} marked.</span>
          </p>
          {line ? (
            <>
              <Field label="What is it?">{(id) => <select id={id} value={kind} onChange={(e) => setKind(e.target.value)} className="field">{options.map((o) => <option key={o.label}>{o.label}</option>)}</select>}</Field>
              <Field label="Real length, ft">{number(assumed ? standard : length, setLength, { disabled: assumed })}</Field>
              {standard && <label className="flex min-h-11 items-start gap-2.5 text-[15px]"><input type="checkbox" checked={unknown} onChange={(e) => setUnknown(e.target.checked)} className="mt-0.5 size-5 shrink-0 accent-ink" />I don&apos;t know it, use the usual {standard} ft</label>}
            </>
          ) : (
            <div className="grid grid-cols-2 gap-3">
              <Field label="Width, ft">{number(dims.w, (w) => setDims({ ...dims, w }))}</Field>
              <Field label="Height, ft">{number(dims.h, (h) => setDims({ ...dims, h }))}</Field>
            </div>
          )}
          {error && <Notice kind="bad">{error}</Notice>}
          <Button type="submit" variant="primary" busy={busy} disabled={marks.length < need} className="w-full">Use this size</Button>
          {marks.length > 0 && <Button variant="quiet" className="w-full" onClick={() => setMarks([])}>Clear the marks</Button>}
        </div>
      </form>
    </Modal>
  )
}
