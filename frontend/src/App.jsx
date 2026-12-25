import { CircleUserRound, LogOut } from 'lucide-react'
import { Component, createContext, lazy, Suspense, useContext, useEffect, useState } from 'react'
import { Link, NavLink, Route, Routes, useLocation, useNavigate } from 'react-router-dom'

import AuthDialog from './components/AuthDialog.jsx'
import { Button, Loading, Notice, ToastProvider } from './components/ui.jsx'
import CataloguePage from './pages/CataloguePage.jsx'
import Dashboard from './pages/Dashboard.jsx'
import HowItWorks from './pages/HowItWorks.jsx'
import { api } from './services/api.js'

const ProjectPage = lazy(() => import('./pages/ProjectPage.jsx'))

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
      <div className="mx-auto max-w-lg px-4 py-24">
        <Notice kind="bad">This screen stopped working. Your saved project is safe.</Notice>
        <Button className="mt-4" onClick={() => window.location.reload()}>Reload the page</Button>
      </div>
    )
  }
}

function Header({ user, onAuth, onSignOut }) {
  const { pathname } = useLocation()
  const link = ({ isActive }) => `rounded-lg px-2.5 py-2 text-[15px] font-medium hover:bg-ink/5 sm:px-3.5 ${isActive ? 'underline decoration-1 underline-offset-8' : ''}`
  return (
    <header className={pathname === '/' ? 'bg-canvas' : ''}>
      <div className="wrap flex h-18 items-center gap-1 sm:gap-2">
        <Link to="/" className="mr-auto flex items-center gap-2.5 text-xl font-semibold tracking-tight">
          <img src="/favicon.svg" alt="" className="size-8" /> <span className="max-sm:sr-only">Facade Planner</span>
        </Link>
        <nav className="flex" aria-label="Main">
          <NavLink to="/" end className={link}>Projects</NavLink>
          <NavLink to="/materials" className={link}>Materials</NavLink>
          <NavLink to="/how-it-works" className={link}>How it works</NavLink>
        </nav>
        {user?.guest ? (
          <Button size="sm" icon={CircleUserRound} onClick={onAuth}><span className="max-sm:sr-only">Sign in</span></Button>
        ) : user && (
          <Button size="sm" variant="ghost" icon={LogOut} onClick={onSignOut} title={`Signed in as ${user.email}`}>
            <span className="max-sm:sr-only">Sign out</span>
          </Button>
        )}
      </div>
    </header>
  )
}

// Browsers block the session cookie when another site shows this app in a frame, as Hugging Face does
const framed = window.self !== window.top

function OpenInTab() {
  return (
    <main className="mx-auto max-w-lg px-4 py-24 text-center">
      <h1 className="text-4xl">Facade Planner</h1>
      <p className="mt-3">Open the app in its own tab, so it can save your projects.</p>
      <a href={window.location.href} target="_blank" rel="noopener" className="mt-5 inline-block rounded-lg bg-brand px-5 py-3 font-semibold text-white">Open Facade Planner</a>
    </main>
  )
}

export default function App() {
  return framed ? <OpenInTab /> : <Planner />
}

function Planner() {
  const [user, setUser] = useState(null)
  const [caps, setCaps] = useState(null)
  const [error, setError] = useState(null)
  const [auth, setAuth] = useState(null)
  const navigate = useNavigate()
  const { pathname } = useLocation()

  useEffect(() => {
    let live = true
    // Everyone starts as a guest, so nobody has to register before trying the app
    Promise.all([startSession(), api.capabilities()])
      .then(([me, c]) => { if (live) { setUser(me); setCaps(c) } })
      .catch((e) => live && setError(e.message))
    return () => { live = false }
  }, [])
  useEffect(() => { window.scrollTo(0, 0) }, [pathname])

  const signOut = async () => {
    await api.logout().catch(() => {})
    window.location.assign('/')
  }

  return (
    <ToastProvider>
      <AppContext value={{ user, caps, openAuth: setAuth }}>
        <Header user={user} onAuth={() => setAuth('login')} onSignOut={signOut} />
        <ErrorBoundary key={pathname.split('/').slice(0, 3).join('/')}>
          {error ? (
            <div className="mx-auto max-w-lg px-4 py-24">
              <Notice kind="bad">{error}</Notice>
              <Button className="mt-4" onClick={() => window.location.reload()}>Try again</Button>
            </div>
          ) : !user || !caps ? <Loading /> : (
            <Suspense fallback={<Loading />}>
              <Routes>
                <Route path="/" element={<Dashboard key={user.id} />} />
                <Route path="/materials" element={<CataloguePage key={user.id} />} />
                <Route path="/how-it-works" element={<HowItWorks />} />
                <Route path="/projects/:id/:step?" element={<ProjectPage key={user.id} />} />
                <Route path="*" element={<div className="px-4 py-24 text-center"><h1 className="text-2xl">Page not found</h1><Link to="/" className="mt-3 inline-block font-semibold text-brand underline">Go to your projects</Link></div>} />
              </Routes>
            </Suspense>
          )}
        </ErrorBoundary>
        {auth && <AuthDialog start={auth} onClose={() => setAuth(null)} onDone={(u) => { setUser(u); setAuth(null); if (pathname !== '/') navigate('/') }} />}
      </AppContext>
    </ToastProvider>
  )
}
