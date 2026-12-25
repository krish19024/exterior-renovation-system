import { MoveHorizontal } from 'lucide-react'
import { useState } from 'react'

/** Drag, tap or use the arrow keys to move the divider. */
export default function BeforeAfter({ before, after, ratio, alt = 'house', start = 50, grip = '50%', className = '' }) {
  const [at, setAt] = useState(start)
  return (
    <div className={`relative w-full touch-pan-y overflow-hidden rounded-xl bg-ink select-none has-focus-visible:outline-3 has-focus-visible:outline-offset-2 has-focus-visible:outline-ink ${className}`} style={{ aspectRatio: ratio }}>
      <img src={after} alt={`Redesigned ${alt}`} className="absolute inset-0 size-full object-cover object-left-top" draggable={false} />
      <img
        src={before} alt={`Original ${alt}`} draggable={false}
        className="absolute inset-0 size-full object-cover object-left-top" style={{ clipPath: `inset(0 ${100 - at}% 0 0)` }}
      />
      <span className="absolute top-3 left-3 rounded-md bg-ink/80 px-2.5 py-1 text-sm font-medium text-white">Before</span>
      <span className="absolute top-3 right-3 rounded-md bg-sun px-2.5 py-1 text-sm font-medium text-ink">After</span>
      <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-white" style={{ left: `${at}%` }}>
        <span className="absolute left-1/2 flex size-14 -translate-1/2 items-center justify-center rounded-full bg-white text-ink shadow-lg" style={{ top: grip }}>
          <MoveHorizontal size={20} aria-hidden />
        </span>
      </div>
      <input
        type="range" min="0" max="100" value={at} onChange={(e) => setAt(Number(e.target.value))}
        aria-label="Move the divider between before and after"
        className="absolute inset-0 size-full cursor-ew-resize opacity-0"
      />
    </div>
  )
}
