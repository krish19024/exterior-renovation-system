import gsap from 'gsap'
import { useEffect, useRef, useState } from 'react'

import { calm } from '../services/count.js'
import { openHouse, supports3D } from '../services/house3d.js'
import { StageTag } from './PhotoStage.jsx'

const STAGE = [0xec / 255, 0xeb / 255, 0xe8 / 255]
const MOST = { turn: 12, tilt: 7 } // farther than this the photo has nothing to show
const within = (v, most) => Math.min(Math.max(v, -most), most)
// Trees and wires tear when they turn. The sample house has 5 gaps per row, a photo full of palms 13
const reachOf = (house) => within(6 / house.gaps, 1)

/**
 * The photo and the design as one surface in space, made from a depth map of the photo.
 * A new design arrives from the nearest part of the house to the farthest.
 */
export default function House3D({ before, after, depth, ratio, showBefore, onFail }) {
  const holder = useRef(null)
  const latest = useRef({})
  const [house, setHouse] = useState(null)
  const [moved, setMoved] = useState(false)
  const shown = useRef(before)
  const drag = useRef(null)

  useEffect(() => { latest.current = { before, onFail } })

  useEffect(() => {
    let live = true
    let open = null
    if (!supports3D()) {
      latest.current.onFail('This browser cannot show 3D. The photo still works.')
      return undefined
    }
    openHouse(holder.current, { depthUrl: depth, from: latest.current.before, ratio, page: STAGE, fade: [0.05, 0.05, 0.07, 0], columns: window.innerWidth < 700 ? 300 : 640, onLost: () => latest.current.onFail('The 3D view was closed by the browser. Open it again.') })
      .then((made) => {
        if (!live) { made.close(); return }
        open = made
        shown.current = latest.current.before
        made.onResize = ({ width, height }) => {
          const w = Math.min(width, height * ratio) * 0.94
          made.view.box = { x: (width - w) / 2, y: (height - w / ratio) / 2, width: w }
        }
        made.start()
        const reach = reachOf(made)
        const pose = { turn: 8 * reach, tilt: 2.5 * reach }
        if (calm()) { Object.assign(made.view, pose); made.draw() } else gsap.to(made.view, { ...pose, duration: 1.6, ease: 'power2.inOut', onUpdate: made.draw })
        setHouse(made)
      })
      .catch((e) => live && latest.current.onFail(e.message))
    return () => {
      live = false
      if (open) { gsap.killTweensOf(open.view); open.close() }
      setHouse(null)
    }
  }, [depth, ratio])

  // From the picture on screen to the one that should be there
  const wanted = showBefore ? before : after
  useEffect(() => {
    if (!house) return undefined
    let live = true
    Promise.all([house.picture(shown.current), house.picture(wanted)]).then(([from, to]) => {
      if (!live) return
      const held = showBefore || shown.current === before
      const first = shown.current === before && !showBefore && wanted !== before
      shown.current = wanted
      gsap.killTweensOf(house.view, 'sweep,glow')
      if (from === to || calm() || (held && !first)) {
        house.show(to)
        Object.assign(house.view, { sweep: 0, glow: 0 })
        house.draw()
        return
      }
      house.show(from, to)
      gsap.timeline({ onUpdate: house.draw, onComplete: () => { house.show(to); house.view.sweep = 0; house.draw() } })
        .fromTo(house.view, { sweep: 0 }, { sweep: 1, duration: 1.5, ease: 'power1.inOut' })
        .fromTo(house.view, { glow: 0 }, { keyframes: { glow: [0, 1, 1, 0] }, duration: 1.5 }, 0)
    }).catch((e) => live && latest.current.onFail(e.message))
    return () => { live = false }
  }, [house, wanted, before, showBefore])

  const go = (turn, tilt) => {
    setMoved(true)
    const reach = reachOf(house)
    gsap.to(house.view, { turn: within(turn, MOST.turn * reach), tilt: within(tilt, MOST.tilt * reach), duration: calm() ? 0 : 0.6, ease: 'power3.out', overwrite: 'auto', onUpdate: house.draw })
  }
  const keys = { ArrowLeft: [-4, 0], ArrowRight: [4, 0], ArrowUp: [0, 2.5], ArrowDown: [0, -2.5] }

  return (
    <div
      ref={holder} role="application" tabIndex={0} aria-label="3D view of the house. Drag, or use the arrow keys, to look around."
      className="absolute inset-0 cursor-grab touch-pan-y select-none active:cursor-grabbing focus-visible:-outline-offset-2"
      onPointerDown={(e) => {
        if (!house) return
        e.currentTarget.setPointerCapture(e.pointerId)
        drag.current = { x: e.clientX, y: e.clientY, turn: house.view.turn, tilt: house.view.tilt }
      }}
      onPointerMove={(e) => {
        const d = drag.current
        if (d) go(d.turn - ((e.clientX - d.x) / e.currentTarget.clientWidth) * 45, d.tilt + ((e.clientY - d.y) / e.currentTarget.clientHeight) * 24)
      }}
      onPointerUp={() => { drag.current = null }} onPointerCancel={() => { drag.current = null }}
      onKeyDown={(e) => {
        if (!house || !keys[e.key]) return
        e.preventDefault()
        go(house.view.turn + keys[e.key][0], house.view.tilt + keys[e.key][1])
      }}
    >
      {!house ? <StageTag>Working out the depth</StageTag> : !moved && <p className="tag appear pointer-events-none absolute top-3 left-3 lg:top-6 lg:left-6">Drag to look around</p>}
    </div>
  )
}
