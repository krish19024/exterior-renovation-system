import { useGSAP } from '@gsap/react'
import gsap from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { useEffect, useRef, useState } from 'react'

import BeforeAfter from '../../components/BeforeAfter.jsx'
import story from '../../data/story.json'
import { calm } from '../../services/count.js'
import { inr, num } from '../../services/format.js'
import { openHouse, supports3D } from '../../services/house3d.js'

gsap.registerPlugin(useGSAP, ScrollTrigger)

const RATIO = 4 / 3
const BEFORE = '/story/before.jpg'
const AFTER = '/story/after.jpg'
const count = story.sections.length

const STEPS = [
  { title: 'It starts with one photo', text: 'This is a real house in Dharusan, Gujarat.' },
  { title: 'Every surface gets an outline', text: `The app finds the walls, windows and doors. You check the lines and add what it missed. This house has ${count} sections.` },
  { title: 'The photo gets depth', text: 'A small AI model works out what is near and what is far. It runs on our own server, so the photo stays there.' },
  { title: 'Materials land on the real surfaces', text: 'Stone on the pillar, wood in the verandah, glass for the railings. All drawn to scale from the height of the front door.' },
]

function Bill({ total }) {
  return (
    <>
      <ul className="divide-y divide-line border-y border-line">
        {story.bill.map((row) => (
          <li key={row.name} data-row className="flex items-center gap-3 py-2 lg:py-2.5">
            <span aria-hidden className="flex size-9 shrink-0 overflow-hidden rounded-lg border border-ink/15">{row.colors.map((c) => <i key={c} className="flex-1" style={{ background: c }} />)}</span>
            <span className="min-w-0 flex-1"><span className="block truncate font-medium">{row.name}</span><span className="nums block text-sm text-muted">{num(row.measure)} {row.unit}</span></span>
            <span className="nums">{inr(row.cost)}</span>
          </li>
        ))}
      </ul>
      <p ref={total} className="price nums mt-4 text-[2.75rem] lg:mt-6 lg:text-[3.5rem]">{inr(story.total)}</p>
      <p className="mt-2 text-muted">Material and labour at sample rates. A plan, not a quotation.</p>
    </>
  )
}

const TITLE = 'text-[2.25rem] leading-[1.04] tracking-[-0.045em] lg:text-[3.25rem]'

/** Without motion or without 3D: the same story as a page to read. */
function Still() {
  return (
    <section aria-label="An example, start to finish" className="grid gap-10 px-4 py-20 sm:px-6 lg:grid-cols-[1.4fr_1fr] lg:gap-16 lg:px-10">
      <div className="relative aspect-4/3 overflow-hidden rounded-[18px] lg:sticky lg:top-10 lg:self-start"><BeforeAfter before={BEFORE} after={AFTER} alt="house in Dharusan" /></div>
      <div className="space-y-12">
        {STEPS.map((s) => <div key={s.title}><h2>{s.title}</h2><p className="mt-3 text-lg text-muted">{s.text}</p></div>)}
        <div><h2 className="mb-5">The cost adds up</h2><Bill /></div>
      </div>
    </section>
  )
}

export default function Story() {
  const [still, setStill] = useState(() => calm() || !supports3D())
  return still ? <Still /> : <Moving onFail={() => setStill(true)} />
}

function Moving({ onFail }) {
  const root = useRef(null)
  const stage = useRef(null)
  const total = useRef(null)
  const failed = useRef(onFail)
  const [house, setHouse] = useState(null)

  useEffect(() => { failed.current = onFail })
  useEffect(() => {
    let live = true
    let open = null
    openHouse(stage.current, {
      depthUrl: '/story/depth.png', ratio: RATIO, from: BEFORE, to: AFTER, outlines: story.sections,
      fade: [0.1, 0.1, 0.2, 0], columns: window.innerWidth < 700 ? 300 : 640, onLost: () => failed.current(),
    }).then((made) => {
      if (!live) { made.close(); return }
      open = made
      made.onResize = ({ width, height }) => {
        const wide = width >= 1024
        const w = wide ? Math.min(width * 0.74, (height - 40) * RATIO) : Math.min(width * 1.28, height * 0.52 * RATIO)
        made.view.box = wide
          ? { x: width - w + w * 0.03, y: (height - w / RATIO) / 2, width: w }
          : { x: (width - w) / 2, y: 20, width: w }
      }
      made.start()
      setHouse(made)
    }).catch(() => live && failed.current())
    return () => { live = false; open?.close() }
  }, [])

  useGSAP((_, contextSafe) => {
    if (!house) return undefined
    const { view, draw } = house
    const steps = gsap.utils.toArray('[data-step]')
    const bill = { sum: 0 }
    const write = () => { total.current.textContent = inr(bill.sum) }
    const line = gsap.timeline({
      defaults: { ease: 'none' },
      onUpdate: draw,
      scrollTrigger: { trigger: root.current, start: 'top top', end: 'bottom bottom', scrub: 0.6 },
    })
    const change = (n, at) => line
      .to(steps[n - 1], { opacity: 0, y: -24, duration: 0.35, ease: 'power1.in' }, at)
      .fromTo(steps[n], { opacity: 0, y: 28 }, { opacity: 1, y: 0, duration: 0.45, ease: 'power2.out' }, at + 0.35)

    change(1, 0.7)
    line.to(view, { drawn: 1, duration: 1.7, ease: 'power1.inOut' }, 0.8)
    change(2, 3)
    line.to(view, { clay: 1, duration: 1, ease: 'sine.inOut' }, 3)
      .to(view, { turn: -11, tilt: 3.5, duration: 2, ease: 'sine.inOut' }, 3)
      .to(view, { lines: 0, duration: 0.6 }, 4.6)
    change(3, 5.1)
    line.to(view, { sweep: 1, duration: 2, ease: 'sine.inOut' }, 5.3)
      .to(view, { keyframes: { glow: [0, 1, 1, 0] }, duration: 2 }, 5.3)
      .to(view, { turn: 10, tilt: 2, duration: 2.4, ease: 'sine.inOut' }, 5.2)
    change(4, 7.7)
    line.to(view, { turn: 1.5, tilt: 0.5, duration: 1.9, ease: 'sine.inOut' }, 7.8)
      .from('[data-row]', { opacity: 0, x: -16, duration: 0.35, stagger: 0.3, ease: 'power2.out' }, 8.2)
      .fromTo(bill, { sum: 0 }, { sum: story.total, duration: 1.3, ease: 'power1.out', onUpdate: write }, 8.25)
      .to({}, { duration: 0.9 })

    // The house follows the mouse a little, so it is clear that it is not a video
    const nudge = gsap.quickTo(view, 'nudge', { duration: 0.9, ease: 'power3', onUpdate: draw })
    const follow = contextSafe((e) => { if (e.pointerType === 'mouse') nudge((e.clientX / window.innerWidth - 0.5) * -5) })
    const holder = stage.current
    holder.addEventListener('pointermove', follow)
    return () => holder.removeEventListener('pointermove', follow)
  }, { dependencies: [house], scope: root })

  return (
    <section ref={root} aria-label="An example, start to finish" className="relative h-[620vh]">
      <div className="sticky top-0 h-dvh overflow-hidden bg-white">
        <div ref={stage} className="absolute inset-0">{!house && <img src={BEFORE} alt="" className="appear absolute top-1/2 right-0 hidden w-[62%] -translate-y-1/2 opacity-40 lg:block" />}</div>
        <div className="pointer-events-none absolute inset-x-4 bottom-3 h-[45dvh] sm:inset-x-6 lg:inset-x-10 lg:bottom-14 lg:h-auto lg:w-[24rem]">
          {STEPS.map((s, i) => (
            <div key={s.title} data-step className={`absolute inset-x-0 max-lg:top-0 lg:bottom-0 ${i ? 'opacity-0' : ''}`}>
              <h2 className={TITLE}>{s.title}</h2>
              <p className="mt-4 text-lg text-muted">{s.text}</p>
            </div>
          ))}
          <div data-step className="absolute inset-x-0 opacity-0 max-lg:top-0 lg:bottom-0">
            <h2 className={`${TITLE} mb-6 max-lg:sr-only`}>The cost adds up</h2>
            <Bill total={total} />
          </div>
        </div>
      </div>
    </section>
  )
}
