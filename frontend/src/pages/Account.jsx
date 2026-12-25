import { useState } from 'react'

import { useApp } from '../App.jsx'
import SiteHeader from '../components/SiteHeader.jsx'
import { Button, Field, Modal, Notice, useToast } from '../components/ui.jsx'
import { api } from '../services/api.js'
import { plural } from '../services/format.js'

function Password() {
  const { user } = useApp()
  const toast = useToast()
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)
  const submit = async (e) => {
    e.preventDefault()
    const form = e.currentTarget
    setBusy('Changing the password')
    setError(null)
    try {
      await api.changePassword(Object.fromEntries(new FormData(form)))
      form.reset()
      toast.say('Your password is changed. Other devices are signed out.')
    } catch (err) { setError(err.message) }
    setBusy(null)
  }
  return (
    <form onSubmit={submit} className="max-w-md space-y-5">
      <input type="email" autoComplete="username" value={user.email} readOnly hidden />
      <Field label="Current password">{(id) => <input id={id} name="current" type="password" required autoComplete="current-password" className="field" />}</Field>
      <Field label="New password" hint="At least 8 characters.">{(id) => <input id={id} name="new" type="password" required minLength={8} maxLength={128} autoComplete="new-password" className="field" />}</Field>
      {error && <Notice kind="bad">{error}</Notice>}
      <Button type="submit" variant="primary" busy={busy}>Change the password</Button>
    </form>
  )
}

function DeleteAccount({ onClose }) {
  const { projects } = useApp()
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)
  const submit = async (e) => {
    e.preventDefault()
    const password = new FormData(e.currentTarget).get('password')
    setBusy('Deleting the account')
    setError(null)
    try {
      await api.deleteAccount(password)
      window.location.assign('/')
    } catch (err) { setError(err.message); setBusy(null) }
  }
  return (
    <Modal title="Delete your account?" onClose={onClose}>
      <form onSubmit={submit} className="space-y-5">
        <p>{projects.length ? `${plural(projects.length, 'project')} with all photos, designs and reports will be deleted too.` : 'Your own materials will be deleted too.'} This cannot be undone.</p>
        <Field label="Password">{(id) => <input id={id} name="password" type="password" required autoFocus autoComplete="current-password" className="field" />}</Field>
        {error && <Notice kind="bad">{error}</Notice>}
        <div className="flex flex-wrap gap-2">
          <Button type="submit" busy={busy} className="border-bad text-bad hover:border-bad hover:bg-bad-soft">Delete the account</Button>
          <Button variant="quiet" onClick={onClose}>Keep it</Button>
        </div>
      </form>
    </Modal>
  )
}

function Section({ title, text, children }) {
  return (
    <section className="grid gap-x-16 gap-y-5 border-t border-line py-9 lg:grid-cols-[1fr_1.4fr]">
      <div><h2>{title}</h2><p className="mt-2 max-w-[40ch] text-muted">{text}</p></div>
      <div>{children}</div>
    </section>
  )
}

export default function Account() {
  const { user } = useApp()
  const toast = useToast()
  const [deleting, setDeleting] = useState(false)
  const signOutOthers = () => api.logoutOthers().then(() => toast.say('Every other device is signed out.'), toast.bad)
  return (
    <div className="min-h-dvh">
      <SiteHeader />
      <main className="px-4 pt-2 pb-16 sm:px-6">
        <h1 className="text-[2.125rem] tracking-[-0.04em] sm:text-4xl">Your account</h1>
        <p className="mt-1.5 mb-9 break-words text-muted">{user.name}, {user.email}</p>
        <Section title="Password" text="Changing it signs you out everywhere else."><Password /></Section>
        <Section title="Other devices" text="For a phone you lost or a shared computer."><Button onClick={signOutOthers}>Sign out everywhere else</Button></Section>
        <Section title="Delete the account" text="Removes your projects, photos, designs, reports and materials for good."><Button variant="danger" className="-ml-3" onClick={() => setDeleting(true)}>Delete account</Button></Section>
      </main>
      {deleting && <DeleteAccount onClose={() => setDeleting(false)} />}
    </div>
  )
}
