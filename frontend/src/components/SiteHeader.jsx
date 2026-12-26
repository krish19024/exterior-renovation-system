import { Menu, X } from 'lucide-react'
import { useState } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'

import { useApp } from '../App.jsx'
import { IconButton } from './ui.jsx'

export default function SiteHeader({ className = '' }) {
  const { user, projects, signOut } = useApp()
  const { pathname } = useLocation()
  const [open, setOpen] = useState(false)
  const link = ({ isActive }) => `flex h-11 items-center text-[15px] max-sm:h-12 max-sm:px-4 max-sm:text-base ${isActive ? 'font-semibold' : 'hover:underline underline-offset-4'}`
  return (
    <header className={`relative z-30 flex h-15 items-center justify-between px-4 sm:px-6 ${className}`}>
      <Link to="/home" className="flex items-center gap-2.5 text-[17px] font-semibold tracking-[-0.02em]"><img src="/favicon.svg" alt="" className="size-7.5" />Facade Planner</Link>
      <IconButton icon={open ? X : Menu} label={open ? 'Close the menu' : 'Menu'} aria-expanded={open} onClick={() => setOpen(!open)} className="-mr-2.5 sm:hidden" />
      <nav aria-label="Main" onClick={() => setOpen(false)} className={`gap-7 max-sm:absolute max-sm:inset-x-0 max-sm:top-full max-sm:flex-col max-sm:gap-0 max-sm:border-b max-sm:border-line max-sm:bg-white max-sm:pb-2 sm:flex ${open ? 'flex appear' : 'max-sm:hidden'}`}>
        {projects.length > 0 && <NavLink to="/" end className={link}>Projects</NavLink>}
        <NavLink to="/materials" className={link}>Materials</NavLink>
        <NavLink to="/how-it-works" className={link}>How it works</NavLink>
        {user.guest
          ? <Link to="/sign-in" state={{ from: pathname }} className={link({})}>Sign in</Link>
          : <><NavLink to="/account" className={link}>Account</NavLink><button type="button" onClick={signOut} className={link({})}>Sign out</button></>}
      </nav>
    </header>
  )
}
