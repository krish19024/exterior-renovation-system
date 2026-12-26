import { useEffect, useState } from 'react'

import { Outlines, Picture, StageTag } from '../../components/PhotoStage.jsx'
import { Button, Choice, Field, Modal, Notice } from '../../components/ui.jsx'
import Workspace from '../../components/Workspace.jsx'
import { useApp } from '../../App.jsx'
import { api } from '../../services/api.js'
import { plural } from '../../services/format.js'
import { useUpload } from '../../services/upload.js'

const FLOORS = [1, 2, 3, 4, 5, 6].map((n) => ({ value: n, label: String(n) }))

export default function PhotoStep({ project, act, go, finding, findSections }) {
  const { max_mb: maxMb, min_width: minWidth, min_height: minHeight } = useApp().caps.upload
  const { image, regions } = project
  const quality = image?.quality
  const [name, setName] = useState(project.name)
  const upload = useUpload({
    projectId: project.id,
    needsYes: regions.length > 0,
    onDone: (updated) => act(() => updated),
  })

  // The search for walls and windows starts by itself, so it is often done before the name is typed
  const wanted = Boolean(image && findSections && !regions.length && !finding && !upload.picked)
  useEffect(() => { if (wanted) findSections() }, [wanted, findSections])

  const saveName = () => {
    const next = name.trim()
    if (!next) setName(project.name)
    else if (next !== project.name) act(() => api.updateProject(project.id, { name: next }))
  }

  const stage = (
    <div {...upload.area} className="absolute inset-0">
      <input {...upload.input} />
      {upload.picked ? <img src={upload.picked.url} alt="The photo you chose" className="size-full object-contain" /> : image && (
        <div className="frame">
          <Picture src={image.url} alt="Your house" />
          <Outlines image={image} regions={regions} look={() => ({ stroke: '#ffffff', strokeWidth: 2.5 })} />
        </div>
      )}
      {!image && !upload.picked && (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-4 p-6 text-center">
          <p className="text-xl font-semibold">This project has no photo yet</p>
          <Button variant="onPhoto" onClick={upload.choose}>Choose a photo</Button>
        </div>
      )}
      {upload.dragging && <div className="absolute inset-0 flex items-center justify-center bg-ink/70 text-2xl font-semibold text-white">Drop the photo here</div>}
      {upload.busy ? <StageTag>{upload.busy}</StageTag>
        : finding === 'busy' ? <StageTag>Finding walls, windows and doors</StageTag>
          : finding && regions.length > 0 && <StageTag>{plural(regions.length, 'section')} found</StageTag>}
    </div>
  )

  return (
    <Workspace
      ratio={image ? image.width / image.height : 4 / 3} stage={stage}
      action={image && <Button variant="primary" disabled={Boolean(upload.busy)} onClick={() => go('sections')}>Check the sections</Button>}
      back={<Button variant="quiet" onClick={upload.choose} disabled={Boolean(upload.busy)}>{image ? 'Use a different photo' : 'Choose a photo'}</Button>}
    >
      <div>
        <h2>{!image ? 'Add a photo' : quality.warnings.length ? 'This photo will work' : 'Good photo'}</h2>
        {image && !quality.warnings.length && <p className="mt-2 text-muted">Light, focus and size are fine. Location data is removed.</p>}
        {!image && <p className="mt-2 text-muted">Stand in front, fit the whole house in, and take it in daylight. JPG or PNG, up to {maxMb} MB, at least {minWidth} by {minHeight} pixels.</p>}
      </div>
      {upload.error && (
        <Notice kind="bad">
          <p>{upload.error}</p>
          {image && upload.picked && <button type="button" onClick={upload.clear} className="underlined mt-1 font-medium">Keep the photo you had</button>}
        </Notice>
      )}
      {quality?.warnings.map((w) => <Notice key={w}>{w}</Notice>)}
      <Field label="Project name">
        {(id) => (
          <input
            id={id} value={name} maxLength={80} autoComplete="off" className="field"
            onChange={(e) => setName(e.target.value)} onFocus={(e) => e.target.select()} onBlur={saveName} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
          />
        )}
      </Field>
      <div>
        <p className="mb-1.5 text-sm font-medium">Floors in this photo</p>
        <Choice label="Floors in this photo" options={FLOORS} value={project.storeys} onChange={(storeys) => act(() => api.updateProject(project.id, { storeys }))} />
        <p className="mt-1.5 text-sm text-muted">Used to guess sizes until you measure.</p>
      </div>
      {image && (
        <details className="border-t border-line pt-1 text-[15px]">
          <summary className="underlined flex h-11 items-center text-muted hover:text-ink">Photo size and tips</summary>
          <dl className="nums grid grid-cols-[auto_1fr] gap-x-5 gap-y-1">
            {quality.original_width && <><dt className="text-muted">Your photo</dt><dd>{quality.original_width} x {quality.original_height} px</dd></>}
            <dt className="text-muted">Used here</dt><dd>{image.width} x {image.height} px</dd>
          </dl>
          <ul className="mt-3 list-disc space-y-1 pb-2 pl-5 text-muted">
            <li>Stand straight in front, not at a steep angle.</li>
            <li>Fit the whole front of the house in.</li>
            <li>Take it in daylight, with the sun behind you.</li>
            <li>Move vehicles and clothes lines out of view.</li>
          </ul>
        </details>
      )}
      {upload.asking && (
        <Modal title="Use the new photo?" onClose={upload.clear}>
          <p>The sections, materials and prices you have now belong to the old photo and will be cleared.</p>
          <div className="mt-6 flex gap-2">
            <Button onClick={upload.confirm}>Use the new photo</Button>
            <Button variant="quiet" onClick={upload.clear}>Keep the old one</Button>
          </div>
        </Modal>
      )}
    </Workspace>
  )
}
