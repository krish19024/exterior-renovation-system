import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'

import { useApp } from '../App.jsx'
import { Button, Field, Notice } from '../components/ui.jsx'
import { api } from '../services/api.js'

export default function SignIn() {
  const { signIn } = useApp()
  const navigate = useNavigate()
  const { state } = useLocation()
  const [creating, setCreating] = useState(Boolean(state?.create))
  const [shown, setShown] = useState(false)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(null)

  const submit = async (e) => {
    e.preventDefault()
    const body = Object.fromEntries(new FormData(e.currentTarget))
    setBusy(creating ? 'Creating your account' : 'Signing in')
    setError(null)
    try {
      const me = await (creating ? api.register(body) : api.login(body))
      await signIn(me)
      navigate(state?.from && state.from !== '/home' ? state.from : '/', { replace: true })
    } catch (err) {
      setError(err.message)
      setBusy(null)
    }
  }

  return (
    <main className="grid min-h-dvh lg:grid-cols-[minmax(0,1fr)_35rem]">
      <div className="relative max-lg:hidden"><img src="/demo-after.jpg?v=4" alt="A house in Surat with slate and wood panels tried on in this app" className="absolute inset-0 size-full object-cover object-[28%_50%]" /></div>
      <div className="flex flex-col px-4 py-4.5 sm:px-18">
        <div className="flex items-center justify-between">
          <Link to="/home" className="flex items-center gap-2.5 text-[17px] font-semibold tracking-[-0.02em]"><img src="/favicon.svg" alt="" className="size-7.5" />Facade Planner</Link>
          <Link to={state?.from ?? '/'} className="flex h-11 items-center hover:underline">Close</Link>
        </div>
        <form onSubmit={submit} className="my-auto w-full space-y-5 py-10">
          <div>
            <h1 className="text-[2.75rem] tracking-[-0.04em]">{creating ? 'Keep your projects on any device' : 'Open your projects on any device'}</h1>
            <p className="mt-3 text-muted">Anything you started here moves into your account.</p>
          </div>
          {creating && <Field label="Name">{(id) => <input id={id} name="name" required maxLength={80} autoComplete="name" autoFocus className="field" />}</Field>}
          <Field label="Email">{(id) => <input id={id} name="email" type="email" required autoComplete="email" autoFocus={!creating} className="field" />}</Field>
          <Field label="Password" hint={creating ? 'At least 8 characters.' : undefined} aside={<button type="button" aria-pressed={shown} onClick={() => setShown(!shown)} className="-my-2 h-9 font-medium hover:underline">{shown ? 'Hide' : 'Show'}</button>}>
            {(id) => <input id={id} name="password" type={shown ? 'text' : 'password'} required minLength={creating ? 8 : 1} autoComplete={creating ? 'new-password' : 'current-password'} className="field" />}
          </Field>
          {error && <Notice kind="bad">{error}</Notice>}
          <Button type="submit" variant="primary" busy={busy} className="w-full">{creating ? 'Create the account' : 'Sign in'}</Button>
          <p className="text-center">
            {creating ? 'Already have one?' : 'New here?'}{' '}
            <button type="button" className="underlined h-11" onClick={() => { setCreating(!creating); setError(null) }}>{creating ? 'Sign in' : 'Create an account'}</button>
          </p>
        </form>
        <p className="text-center text-[15px] text-muted">You can keep planning without an account.</p>
      </div>
    </main>
  )
}
