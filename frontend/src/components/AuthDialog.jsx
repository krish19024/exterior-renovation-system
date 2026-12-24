import { useState } from 'react'

import { api } from '../services/api.js'
import { Button, Field, Modal, Notice } from './ui.jsx'

export default function AuthDialog({ start = 'register', onClose, onDone }) {
  const [mode, setMode] = useState(start)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const creating = mode === 'register'

  const submit = async (e) => {
    e.preventDefault()
    const body = Object.fromEntries(new FormData(e.currentTarget))
    setBusy(true)
    setError(null)
    try {
      onDone(await (creating ? api.register(body) : api.login(body)))
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }

  return (
    <Modal title={creating ? 'Create an account' : 'Sign in'} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <p className="text-muted">
          {creating ? 'Your current projects move into the account, so you can open them on any device.' : 'Open the projects saved in your account. Anything you started here moves into it.'}
        </p>
        {creating && <Field label="Name"><input name="name" required maxLength={80} autoComplete="name" className="field w-full" /></Field>}
        <Field label="Email"><input name="email" type="email" required autoComplete="email" className="field w-full" /></Field>
        <Field label="Password" hint={creating ? 'At least 8 characters.' : undefined}>
          <input name="password" type="password" required minLength={creating ? 8 : 1} autoComplete={creating ? 'new-password' : 'current-password'} className="field w-full" />
        </Field>
        {error && <Notice kind="bad">{error}</Notice>}
        <Button type="submit" variant="primary" busy={busy} className="w-full">{creating ? 'Create account' : 'Sign in'}</Button>
        <p className="text-center text-sm">
          {creating ? 'Already have one?' : 'New here?'}{' '}
          <button type="button" className="font-semibold text-brand underline" onClick={() => { setMode(creating ? 'login' : 'register'); setError(null) }}>
            {creating ? 'Sign in' : 'Create an account'}
          </button>
        </p>
      </form>
    </Modal>
  )
}
