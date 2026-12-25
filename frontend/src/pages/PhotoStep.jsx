import { ImageUp, RefreshCw } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useDropzone } from 'react-dropzone'

import { useApp } from '../App.jsx'
import { Button, Modal, Notice } from '../components/ui.jsx'
import { api } from '../services/api.js'

export default function PhotoStep({ project, setProject }) {
  const { caps } = useApp()
  const { max_mb: maxMb, min_width: minW, min_height: minH } = caps.upload
  const [picked, setPicked] = useState(null) // { file, url }
  const [progress, setProgress] = useState(null)
  const [error, setError] = useState(null)
  const [asking, setAsking] = useState(false)

  useEffect(() => () => { if (picked) URL.revokeObjectURL(picked.url) }, [picked])

  const upload = async (file) => {
    setAsking(false)
    setError(null)
    setProgress(0)
    try {
      setProject(await api.uploadPhoto(project.id, file, setProgress))
      setPicked(null)
    } catch (e) {
      setError(e.message)
    } finally {
      setProgress(null)
    }
  }

  const { getRootProps, getInputProps, isDragActive, open } = useDropzone({
    accept: { 'image/jpeg': ['.jpg', '.jpeg'], 'image/png': ['.png'] },
    maxSize: maxMb * 1024 * 1024,
    multiple: false,
    disabled: progress !== null,
    noClick: Boolean(project.image || picked),
    onDrop: ([file], [refused]) => {
      if (refused) {
        const big = refused.errors[0].code === 'file-too-large'
        setError(big ? `This photo is larger than ${maxMb} MB. Use a smaller copy.` : 'Only JPG and PNG photos are supported.')
        return
      }
      if (!file) return
      setError(null)
      setPicked({ file, url: URL.createObjectURL(file) })
      if (project.regions.length) setAsking(true)
      else upload(file)
    },
  })

  const busy = progress !== null
  const shown = picked?.url ?? project.image?.url
  const quality = project.image?.quality

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
      <section {...getRootProps({ className: 'relative rounded-2xl outline-offset-4' })} aria-label="House photo">
        <input {...getInputProps({ 'aria-label': 'Choose a house photo' })} />
        {shown ? (
          <div className="overflow-hidden rounded-xl bg-[#222222]">
            <img src={shown} alt="Your house" className="mx-auto max-h-[70vh] w-auto" />
          </div>
        ) : (
          <div className={`flex min-h-[480px] cursor-pointer flex-col items-center justify-center rounded-2xl border border-dashed px-6 text-center ${isDragActive ? 'border-brand bg-brand-soft' : 'border-edge bg-white hover:border-brand'}`}>
            <ImageUp size={44} strokeWidth={1.5} className="text-brand" aria-hidden />
            <p className="mt-4 text-3xl font-semibold tracking-tight">Drop a photo of your house here</p>
            <p className="mt-1 text-muted">JPG or PNG, up to {maxMb} MB, at least {minW} x {minH} pixels</p>
            <span className="mt-5 inline-flex h-12 items-center rounded-lg bg-brand px-6 font-semibold text-white">Choose photo</span>
          </div>
        )}
        {isDragActive && shown && <div className="absolute inset-0 flex items-center justify-center rounded-lg bg-brand/85 text-xl font-semibold text-white">Drop to replace the photo</div>}
        {busy && (
          <div role="status" className="absolute inset-0 flex items-center justify-center rounded-lg bg-ink/45">
            <span className="rounded-lg bg-white px-5 py-3 font-medium shadow-lg">{progress < 1 ? `Uploading ${Math.round(progress * 100)}%` : 'Checking the photo'}</span>
          </div>
        )}
      </section>

      <aside className="space-y-4">
        <h2 className="text-2xl">{project.image && !picked ? 'Your photo is ready' : 'Upload a photo'}</h2>
        {error && <Notice kind="bad">{error}</Notice>}
        {quality && !picked && !busy && (
          <>
            {quality.warnings.length ? quality.warnings.map((w) => <Notice key={w} kind="warn">{w}</Notice>) : <Notice kind="good">Image uploaded successfully. Light, focus and size look fine.</Notice>}
            <dl className="grid grid-cols-2 gap-y-1 text-sm">
              <dt className="text-muted">Original size</dt><dd>{quality.original_width} x {quality.original_height} px</dd>
              <dt className="text-muted">Working size</dt><dd>{project.image.width} x {project.image.height} px</dd>
            </dl>
          </>
        )}
        {(project.image || picked) && !busy && <Button icon={RefreshCw} onClick={open}>{error ? 'Try another photo' : 'Replace photo'}</Button>}
        {error && picked && project.image && <Button variant="ghost" onClick={() => { setPicked(null); setError(null) }}>Keep the current photo</Button>}
        <div className="border-t border-line pt-4">
          <h3 className="text-base">For the best result</h3>
          <ul className="mt-2 list-disc space-y-1.5 pl-5 text-muted marker:text-brand">
            <li>Stand straight in front, not at a steep angle.</li>
            <li>Fit the whole front of the house in the frame.</li>
            <li>Shoot in daylight with the sun behind you.</li>
            <li>Move vehicles and clothes lines out of view.</li>
          </ul>
          <p className="mt-3 text-sm text-muted">These are basic quality checks. They cannot tell whether every photo suits a renovation plan. Only you can open your photo, and its location data is removed from the working copy.</p>
        </div>
      </aside>

      {asking && picked && (
        <Modal title="Replace the photo?" onClose={() => { setAsking(false); setPicked(null) }}>
          <p>The marked sections, material choices and previews belong to the old photo and will be cleared.</p>
          <div className="mt-5 flex gap-2">
            <Button variant="primary" onClick={() => upload(picked.file)}>Replace photo</Button>
            <Button onClick={() => { setAsking(false); setPicked(null) }}>Keep the old one</Button>
          </div>
        </Modal>
      )}
    </div>
  )
}
