import { useEffect, useState } from 'react'
import { useDropzone } from 'react-dropzone'

import { useApp } from '../App.jsx'
import { api } from './api.js'

/**
 * Choosing, checking and sending a house photo. Without a project the photo starts a new one.
 *
 * `picked` is the local copy, shown while it uploads. `needsYes` holds the upload back until `confirm()`.
 */
export function useUpload({ projectId, needsYes, onDone }) {
  const { max_mb: maxMb } = useApp().caps.upload
  const [picked, setPicked] = useState(null) // { file, url }
  const [progress, setProgress] = useState(null) // null | 0..1
  const [error, setError] = useState(null)
  const [asking, setAsking] = useState(false)

  useEffect(() => () => { if (picked) URL.revokeObjectURL(picked.url) }, [picked])

  const clear = () => { setPicked(null); setAsking(false); setError(null) }
  const send = async (file) => {
    setAsking(false)
    setProgress(0)
    try {
      await onDone(await api.uploadPhoto(projectId, file, setProgress))
      if (!projectId) return // the new project's page takes over from here
      setPicked(null)
    } catch (e) {
      setError(e.message)
    }
    setProgress(null)
  }

  const drop = useDropzone({
    accept: { 'image/jpeg': ['.jpg', '.jpeg'], 'image/png': ['.png'] },
    maxSize: maxMb * 1024 * 1024,
    multiple: false,
    noClick: true,
    noKeyboard: true,
    disabled: progress !== null,
    onDrop: ([file], [refused]) => {
      if (refused) {
        setError(refused.errors[0].code === 'file-too-large' ? `This photo is larger than ${maxMb} MB. Use a smaller copy.` : 'Only JPG and PNG photos work here.')
        return
      }
      if (!file) return
      setError(null)
      setPicked({ file, url: URL.createObjectURL(file) })
      if (needsYes) setAsking(true)
      else send(file)
    },
  })

  return {
    area: drop.getRootProps({ tabIndex: undefined, role: undefined }),
    input: drop.getInputProps({ 'aria-label': 'House photo' }),
    choose: drop.open,
    dragging: drop.isDragActive,
    picked, error, asking, clear, progress,
    busy: progress === null ? null : progress < 1 ? `Uploading ${Math.round(progress * 100)}%` : 'Checking the photo',
    confirm: () => send(picked.file),
  }
}
