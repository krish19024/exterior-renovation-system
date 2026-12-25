import { ArrowUp, Upload } from 'lucide-react'
import { lazy, Suspense, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { useApp } from '../App.jsx'
import BeforeAfter from '../components/BeforeAfter.jsx'
import SiteHeader from '../components/SiteHeader.jsx'
import { Notice, useToast } from '../components/ui.jsx'
import UploadCover from '../components/UploadCover.jsx'
import { api } from '../services/api.js'
import { useUpload } from '../services/upload.js'

const Story = lazy(() => import('./home/Story.jsx'))

const ASKS = ['Modern look under ₹80,000', 'Warm wood around the door', 'Low cost, no tiles']
const CREDITS = [
  ['Raman Patel', 'https://commons.wikimedia.org/wiki/File:Beautiful_Bungloww,Surat_-_panoramio.jpg'],
  ['My home, amrut joshi', 'https://commons.wikimedia.org/wiki/File:Dharusan,_Gujarat_384285,_India_-_panoramio.jpg'],
]

/** Opens the sample house and hands the sentence to its design assistant. */
function Ask() {
  const { openProject } = useApp()
  const toast = useToast()
  const [text, setText] = useState('')
  const [opening, setOpening] = useState(false)

  const open = async (message) => {
    setOpening(true)
    try {
      const house = await api.openSample()
      await openProject(`${house.id}/design${message ? `?ask=${encodeURIComponent(message)}` : ''}`)
    } catch (e) {
      toast.bad(e)
      setOpening(false)
    }
  }

  return (
    <section aria-labelledby="ask" className="bg-wash px-4 py-20 sm:px-6 lg:px-10 lg:py-28">
      <div className="grid gap-x-16 gap-y-10 lg:grid-cols-[1fr_1.15fr] lg:items-end">
        <div>
          <h2 id="ask" className="max-w-[13ch] text-[2.5rem] leading-none tracking-[-0.045em] lg:text-[4rem]">Now ask this house for something else</h2>
          <p className="mt-5 max-w-[46ch] text-lg text-muted">Name a look or a budget. The app picks a material for every part and stays under your limit.</p>
        </div>
        <div>
          <form onSubmit={(e) => { e.preventDefault(); if (text.trim().length > 1) open(text.trim()) }} className="flex h-17 items-center rounded-2xl border border-edge bg-white pr-2 pl-5 transition-colors has-[input:focus-visible]:border-ink has-[input:focus-visible]:ring-1 has-[input:focus-visible]:ring-ink">
            <input
              value={text} onChange={(e) => setText(e.target.value)} disabled={opening} maxLength={300} enterKeyHint="go" autoComplete="off"
              aria-label="Describe a look or a budget" placeholder={opening ? 'Opening the house' : 'Describe a look or a budget'}
              className="h-full min-w-0 flex-1 bg-transparent text-lg outline-none placeholder:text-[#6a6a6a]"
            />
            <button type="submit" aria-label="Ask" disabled={text.trim().length < 2 || opening} className="flex size-13 shrink-0 items-center justify-center rounded-xl bg-ink text-white transition-colors duration-150 disabled:bg-transparent disabled:text-[#8d8d8d]"><ArrowUp size={22} aria-hidden /></button>
          </form>
          <div className="mt-3 flex flex-wrap gap-2">
            {ASKS.map((t) => <button key={t} type="button" disabled={opening} onClick={() => open(t)} className="h-11 rounded-[10px] bg-white px-4 text-[15px] transition-colors duration-150 hover:bg-sun disabled:text-[#767676]">{t}</button>)}
          </div>
          <p className="mt-6 text-[15px] text-muted">Opens the same house, ready to change. <button type="button" disabled={opening} onClick={() => open()} className="underlined text-ink">Look around first</button></p>
        </div>
      </div>
    </section>
  )
}

function Footer() {
  const [found, setFound] = useState(null)
  useEffect(() => {
    let live = true
    api.evaluation().then((r) => live && setFound(r.sections.detection)).catch(() => {})
    return () => { live = false }
  }, [])
  return (
    <footer className="px-4 pt-20 pb-8 sm:px-6 lg:px-10 lg:pt-28">
      <p className="max-w-[34ch] text-[1.75rem] leading-[1.2] font-medium tracking-[-0.03em] lg:text-[2.25rem]">
        {found ? `We marked ${found.marked} windows and doors by hand to test the app. It found ${found.found} of them on its own.` : 'We tested the app on photos marked by hand.'}
      </p>
      <Link to="/how-it-works" className="underlined mt-5 inline-flex h-11 items-center text-lg">See every result and limit</Link>
      <div className="mt-20 flex flex-wrap justify-between gap-x-10 gap-y-2 border-t border-line pt-6 text-sm text-muted">
        <p>Pictures and costs are for planning. They are not a contractor quotation.</p>
        <p>
          Photos: {CREDITS.map(([name, url], i) => <span key={url}>{i > 0 && ' and '}<a className="underlined" href={url}>{name}</a></span>)},{' '}
          <a className="underlined" href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</a>, edited.
        </p>
      </div>
    </footer>
  )
}

export default function Home() {
  const { caps, openProject } = useApp()
  const upload = useUpload({ onDone: (p) => openProject(`${p.id}/photo`) })

  if (upload.busy) return <UploadCover upload={upload} />
  return (
    <div {...upload.area}>
      <input {...upload.input} />
      <section className="relative flex flex-col bg-white lg:h-dvh lg:max-h-[1100px] lg:min-h-[640px]">
        <SiteHeader />
        <div className="relative z-10 grid gap-x-10 gap-y-6 px-4 pt-6 sm:px-6 lg:pointer-events-none lg:grid-cols-[1fr_400px] lg:px-10 lg:pt-[max(1rem,min(3.6vh,2.25rem))]">
          <h1 className="text-[3.25rem] leading-[0.95] tracking-[-0.06em] sm:text-[4.75rem]">See it before<br />you build it</h1>
          <div className="lg:pointer-events-auto lg:pt-2">
            <p className="max-w-[46ch] text-lg leading-normal">Try new materials on a photo of your own house. Then see how much you need and what it could cost.</p>
            <button type="button" onClick={upload.choose} className="mt-4 flex h-14.5 w-full items-center justify-center gap-3 rounded-xl bg-sun text-[17px] font-semibold transition-colors duration-150 hover:bg-sun-deep active:translate-y-px"><Upload size={20} aria-hidden /> Choose a photo of your house</button>
            <p className="mt-2.5 text-[15px]">JPG or PNG, up to {caps.upload.max_mb} MB. No account needed.</p>
            {upload.error && <Notice kind="bad" className="mt-3">{upload.error}</Notice>}
          </div>
        </div>
        <div className="relative max-lg:mt-4 max-lg:aspect-4/5 max-sm:aspect-3/4 lg:absolute lg:inset-x-0 lg:top-[26.6%] lg:bottom-0 [mask-image:linear-gradient(transparent,black_27%)] max-lg:[mask-image:linear-gradient(transparent,black_14%)]">
          <BeforeAfter before="/demo-before.jpg?v=4" after="/demo-after.jpg?v=4" alt="house in Surat" start={28} grip="62%" left="Before" right="After: slate and wood panels" fit="object-cover max-lg:object-[32%_50%] lg:object-top" />
        </div>
        {upload.dragging && <div className="appear pointer-events-none absolute inset-0 z-40 flex items-center justify-center bg-sun text-[2.5rem] font-semibold tracking-[-0.045em]">Drop the photo here</div>}
      </section>
      <main>
        <Suspense fallback={<div className="h-dvh" />}><Story /></Suspense>
        <Ask />
      </main>
      <Footer />
    </div>
  )
}
