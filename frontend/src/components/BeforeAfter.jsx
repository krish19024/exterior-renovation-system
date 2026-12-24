import { MoveHorizontal } from 'lucide-react'
import { useState } from 'react'

/** Drag, tap or use the arrow keys to move the divider. */
export default function BeforeAfter({ before, after, ratio, alt = 'house', start = 50 }) {
  const [at, setAt] = useState(start)
  return (
    <div className="relative w-full touch-pan-y overflow-hidden rounded-lg bg-ink select-none has-focus-visible:outline-3 has-focus-visible:outline-offset-2 has-focus-visible:outline-sun" style={{ aspectRatio: ratio }}>
      <img src={after} alt={`Redesigned ${alt}`} className="absolute inset-0 size-full object-cover" draggable={false} />
      <img
        src={before} alt={`Original ${alt}`} draggable={false}
        className="absolute inset-0 size-full object-cover" style={{ clipPath: `inset(0 ${100 - at}% 0 0)` }}
      />
      <span className="absolute top-3 left-3 rounded bg-ink/75 px-2 py-0.5 text-sm font-medium text-white">Before</span>
      <span className="absolute top-3 right-3 rounded bg-brand px-2 py-0.5 text-sm font-medium text-white">After</span>
      <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-white" style={{ left: `${at}%` }}>
        <span className="absolute top-1/2 left-1/2 flex size-11 -translate-1/2 items-center justify-center rounded-full bg-white text-brand shadow-md">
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
