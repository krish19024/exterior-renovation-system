import { MoveHorizontal } from 'lucide-react'
import { useState } from 'react'

/** Drag, tap or use the arrow keys to move the line. Fills its holder. `fit` decides how the photos are cropped. */
export default function BeforeAfter({ before, after, alt = 'house', start = 50, grip = '50%', left, right, fit = 'object-cover' }) {
  const [at, setAt] = useState(start)
  return (
    <div className="absolute inset-0 touch-pan-y overflow-hidden select-none has-focus-visible:outline-3 has-focus-visible:-outline-offset-3 has-focus-visible:outline-ink">
      <img src={after} alt={`The ${alt} with new materials`} className={`absolute inset-0 size-full ${fit}`} draggable={false} />
      <img src={before} alt={`The ${alt} today`} draggable={false} className={`absolute inset-0 size-full ${fit}`} style={{ clipPath: `inset(0 ${100 - at}% 0 0)` }} />
      <div aria-hidden className="pointer-events-none absolute inset-y-0 -ml-px w-0.5 bg-white" style={{ left: `${at}%` }}>
        <span className="absolute left-1/2 flex size-14 -translate-1/2 items-center justify-center rounded-full bg-white" style={{ top: grip }}><MoveHorizontal size={20} /></span>
      </div>
      {left && <span className="tag absolute bottom-3 left-3 lg:bottom-6 lg:left-6">{left}</span>}
      {right && <span className="tag absolute right-3 bottom-3 bg-white text-ink lg:right-6 lg:bottom-6">{right}</span>}
      <input
        type="range" min="0" max="100" value={at} onChange={(e) => setAt(Number(e.target.value))}
        aria-label="Move the line between today and the new design" className="absolute inset-0 size-full cursor-ew-resize opacity-0"
      />
    </div>
  )
}
