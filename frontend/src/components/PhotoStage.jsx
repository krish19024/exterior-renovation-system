import { useEffect, useLayoutEffect, useRef, useState } from 'react'

/** Loads a picture before showing it, then wipes it in over the one before. */
export function Picture({ src, alt }) {
  const [shown, setShown] = useState({ now: null, before: null })
  useEffect(() => {
    if (!src || src === shown.now) return undefined
    const img = new Image()
    img.onload = () => setShown((s) => ({ now: src, before: s.now }))
    img.src = src
    return () => { img.onload = null }
  }, [src, shown.now])
  return (
    <>
      {!shown.now && <div className="skeleton absolute inset-0 rounded-none" />}
      {shown.before && <img key={shown.before} src={shown.before} alt="" className="absolute inset-0 size-full" />}
      {shown.now && <img key={shown.now} src={shown.now} alt={alt} className={`absolute inset-0 size-full ${shown.before ? 'wipe-in' : 'appear'}`} />}
    </>
  )
}

/**
 * Outlines over a picture. `look(region)` returns SVG attributes, with strokeWidth in screen pixels, or null to draw nothing.
 * Without `onPick` the lines draw themselves once.
 */
export function Outlines({ image, regions, look, onPick, onHover, className = '' }) {
  const ref = useRef(null)
  const [width, setWidth] = useState(null)
  useLayoutEffect(() => {
    const el = ref.current
    const measure = () => setWidth(el.clientWidth || null)
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(el)
    return () => observer.disconnect()
  }, [])
  return (
    <div ref={ref} className={`absolute inset-0 ${className}`}>
      {width && (
        <svg viewBox={`0 0 ${image.width} ${image.height}`} className="absolute inset-0 size-full" aria-hidden={onPick ? undefined : true}>
          {regions.map((r) => {
            const style = look(r)
            if (!style && !onPick) return null
            const pick = onPick && {
              role: 'button', tabIndex: 0, 'aria-label': r.name,
              onClick: (e) => onPick(r, e.shiftKey || e.ctrlKey || e.metaKey),
              onKeyDown: (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onPick(r, e.shiftKey) } },
              onPointerEnter: () => onHover?.(r), onPointerLeave: () => onHover?.(null),
              onFocus: () => onHover?.(r), onBlur: () => onHover?.(null),
            }
            return (
              <polygon
                key={r.id} points={r.polygon.map((p) => p.join()).join(' ')} strokeLinejoin="round" fill="transparent" pathLength={onPick ? undefined : 1}
                className={onPick ? 'cursor-pointer outline-none transition-[fill,stroke] duration-150' : 'outline-line'}
                {...style} strokeWidth={((style?.strokeWidth ?? 0) * image.width) / width} {...pick}
              />
            )
          })}
        </svg>
      )}
    </div>
  )
}

/** A label in the middle of an outline. */
export function LabelAt({ image, polygon, children }) {
  const middle = (axis, size) => {
    const v = polygon.map((p) => p[axis])
    return ((Math.min(...v) + Math.max(...v)) / 2 / size) * 100
  }
  const within = (v, edge) => `${Math.min(Math.max(v, edge), 100 - edge)}%`
  return <span aria-hidden className="tag pointer-events-none absolute -translate-1/2" style={{ left: within(middle(0, image.width), 12), top: within(middle(1, image.height), 5) }}>{children}</span>
}

/** What is happening to the picture right now, in its top left corner. */
export const StageTag = ({ children, className = '' }) => <span role="status" className={`tag appear absolute top-3 left-3 lg:top-6 lg:left-6 ${className}`}>{children}</span>
