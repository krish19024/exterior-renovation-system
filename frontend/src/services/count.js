import { useEffect, useRef, useState } from 'react'

export const calm = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

/** A number that runs to its new value, so a change of price is seen and not only read. */
export function useCount(value, ms = 600) {
  const [shown, setShown] = useState(value)
  const from = useRef(value)
  useEffect(() => {
    const start = from.current
    if (value === undefined || start === undefined || start === value || calm()) {
      from.current = value
      setShown(value)
      return undefined
    }
    const began = performance.now()
    let frame = requestAnimationFrame(function step(now) {
      const t = Math.min(1, (now - began) / ms)
      from.current = start + (value - start) * (1 - 2 ** (-10 * t)) / (1 - 2 ** -10)
      setShown(from.current)
      if (t < 1) frame = requestAnimationFrame(step)
    })
    return () => cancelAnimationFrame(frame)
  }, [value, ms])
  return shown
}
