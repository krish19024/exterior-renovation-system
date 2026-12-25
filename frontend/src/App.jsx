import { Component, createContext, lazy, Suspense, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { Link, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'

import { Button, buttonClass, Notice, ToastProvider } from './components/ui.jsx'
import Home from './pages/Home.jsx'
import Projects from './pages/Projects.jsx'
import { api } from './services/api.js'

const loadProject = () => import('./pages/project/ProjectPage.jsx')
const ProjectPage = lazy(loadProject)
const Materials = lazy(() => import('./pages/Materials.jsx'))
const HowItWorks = lazy(() => import('./pages/HowItWorks.jsx'))
const Account = lazy(() => import('./pages/Account.jsx'))
const SignIn = lazy(() => import('./pages/SignIn.jsx'))

// One shared request, because React runs effects twice in development and two guests would be created
let starting = null
const startSession = () => (starting ??= api.me().then((me) => me ?? api.guest()))

const AppContext = createContext(null)
export const useApp = () => useContext(AppContext)

class ErrorBoundary extends Component {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() {
    if (!this.state.failed) return this.props.children
    return (
      <main className="mx-auto max-w-md px-4 py-24">
        <Notice kind="bad">This screen stopped working. Your saved project is safe.</Notice>
        <Button className="mt-4" onClick={() => window.location.reload()}>Reload the page</Button>
      </main>
    )
  }
}

// Browsers block the session cookie when another site shows this app in a frame, as Hugging Face does
const framed = window.self !== window.top

function OpenInTab() {
  return (
    <main className="mx-auto max-w-lg px-4 py-24 text-center">
      <h1 className="text-4xl">Facade Planner</h1>
      <p className="mt-3">Open the app in its own tab, so it can save your projects.</p>
      <a href={window.location.href} target="_blank" rel="noopener" className={`${buttonClass('primary')} mt-6`}>Open Facade Planner</a>
    </main>
  )
}

export default function App() {
  return framed ? <OpenInTab /> : <Planner />
}

const Waiting = () => <div role="status" aria-label="Loading" className="flex h-15 items-center px-6"><span className="skeleton size-7.5" /></div>

function Planner() {
  const [user, setUser] = useState(null)
  const [caps, setCaps] = useState(null)
  const [projects, setProjects] = useState(null)
  const [error, setError] = useState(null)
  const { pathname } = useLocation()
  const navigate = useNavigate()

  const refresh = useCallback(() => api.projects().then(setProjects), [])

  useEffect(() => {
    let live = true
    // Everyone starts as a guest, so nobody has to register before trying the app
    startSession()
      .then((me) => Promise.all([me, api.capabilities(), api.projects()]))
      .then(([me, c, list]) => { if (live) { setUser(me); setCaps(c); setProjects(list) } })
      .catch((e) => live && setError(e.message))
    return () => { live = false }
  }, [])
  useEffect(() => { window.scrollTo(0, 0) }, [pathname])

  // The page is loaded before the list changes. Otherwise the first page turns into the list on the way there
  const openProject = useCallback(async (path, state) => { await loadProject(); navigate(`/projects/${path}`, { state }); refresh().catch(() => {}) }, [navigate, refresh])
  const signIn = useCallback(async (me) => { await refresh(); setUser(me) }, [refresh])
  const signOut = useCallback(async () => {
    await api.logout().catch(() => {})
    window.location.assign('/')
  }, [])
  const app = useMemo(() => ({ user, caps, projects, refresh, openProject, signIn, signOut }), [user, caps, projects, refresh, openProject, signIn, signOut])

  if (error) {
    return (
      <main className="mx-auto max-w-md px-4 py-24">
        <Notice kind="bad">{error}</Notice>
        <Button className="mt-4" onClick={() => window.location.reload()}>Try again</Button>
      </main>
    )
  }
  if (!user || !caps || !projects) return <Waiting />
  return (
    <ToastProvider>
      <AppContext value={app}>
        <ErrorBoundary key={pathname.split('/').slice(0, 3).join('/')}>
          <Suspense fallback={<Waiting />}>
            <Routes>
              <Route path="/" element={projects.length ? <Projects /> : <Home />} />
              <Route path="/home" element={<Home />} />
              <Route path="/materials" element={<Materials key={user.id} />} />
              <Route path="/how-it-works" element={<HowItWorks />} />
              <Route path="/sign-in" element={user.guest ? <SignIn /> : <Navigate replace to="/" />} />
              <Route path="/account" element={user.guest ? <Navigate replace to="/sign-in" /> : <Account />} />
              <Route path="/projects/:id/:step?" element={<ProjectPage key={user.id} />} />
              <Route path="*" element={<main className="px-4 py-28 text-center"><h1 className="text-4xl">This page does not exist</h1><Link to="/" className="underlined mt-5 inline-block font-medium">Go to the first page</Link></main>} />
            </Routes>
          </Suspense>
        </ErrorBoundary>
      </AppContext>
    </ToastProvider>
  )
}
