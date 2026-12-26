import { Maximize, Minus, Plus } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Circle, Group, Image as KonvaImage, Layer, Line, Rect, Stage } from 'react-konva'

import { isOpening } from '../services/format.js'
import { StageTag } from './PhotoStage.jsx'
import { IconButton } from './ui.jsx'

const INK = '#222222'
const SUN = '#fff083'
const flat = (pts) => pts.flat()
const trace = (ctx, pts) => {
  ctx.beginPath()
  pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)))
  ctx.closePath()
}
const bounds = (pts) => {
  const xs = pts.map((q) => q[0]), ys = pts.map((q) => q[1])
  return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]
}
const boxArea = (pts) => { const [x0, y0, x1, y1] = bounds(pts); return (x1 - x0) * (y1 - y0) }
const rectFrom = (a, b) => {
  const [x0, y0, x1, y1] = bounds([a, b])
  return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
}
const round = (v) => Math.round(v * 10) / 10

function useImage(url) {
  const [loaded, setLoaded] = useState({})
  useEffect(() => {
    if (!url) return undefined
    const img = new window.Image()
    img.onload = () => setLoaded({ url, img })
    img.src = url
    return () => { img.onload = null }
  }, [url])
  return loaded.url === url ? loaded.img : null
}

/**
 * The photo with its sections on top. It fills its holder. All points in and out are photo pixels.
 *
 * tool: 'select' picks and edits sections, 'rect' drags a box, anything else reports clicks through onPoint.
 */
export default function PhotoCanvas({
  image, regions = [], selected = null, lit = [], tool = 'select', editable = false, draft, marks = [],
  onSelect, onPoint, onRect, onClose, onPolygon, onMark, busy, label = 'House photo with marked sections',
}) {
  const holder = useRef(null)
  const stage = useRef(null)
  const [size, setSize] = useState(null)
  const [view, setView] = useState({ zoom: 1, x: 0, y: 0 })
  const [hover, setHover] = useState(null)
  const [box, setBox] = useState(null)
  const [live, setLive] = useState(null) // outline being dragged: { id, points }
  const photo = useImage(image.url)

  useEffect(() => {
    const el = holder.current
    const observer = new ResizeObserver(([e]) => setSize({ w: e.contentRect.width, h: e.contentRect.height }))
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  const room = size ?? { w: 1, h: 1 }
  const fit = Math.min(room.w / image.width, room.h / image.height)
  const scale = fit * view.zoom
  const left = (room.w - image.width * fit) / 2
  const top = (room.h - image.height * fit) / 2
  const px = (n) => n / scale // constant size on screen at any zoom

  const place = (x, y, zoom) => {
    const w = image.width * fit * zoom, h = image.height * fit * zoom
    const clamp = (v, content, space, origin) => (content <= space
      ? (space - content) / 2 - origin
      : Math.min(-origin, Math.max(space - content - origin, v)))
    return { zoom, x: clamp(x, w, room.w, left), y: clamp(y, h, room.h, top) }
  }
  const zoomTo = (next, at = { x: room.w / 2, y: room.h / 2 }) => {
    const zoom = Math.min(8, Math.max(1, next))
    const k = zoom / view.zoom
    setView(place(at.x - left - (at.x - left - view.x) * k, at.y - top - (at.y - top - view.y) * k, zoom))
  }

  const pointer = () => {
    const at = stage.current?.getPointerPosition()
    if (!at) return null
    return [
      round(Math.min(image.width, Math.max(0, (at.x - left - view.x) / scale))),
      round(Math.min(image.height, Math.max(0, (at.y - top - view.y) / scale))),
    ]
  }

  // Big sections first, so a window inside a wall can still be clicked
  const ordered = useMemo(() => [...regions].sort((a, b) => boxArea(b.polygon) - boxArea(a.polygon)), [regions])
  const active = editable && tool === 'select' && selected ? regions.find((r) => r.id === selected) : null
  const activePoints = active && (live?.id === active.id ? live.points : active.polygon)
  const drawing = tool !== 'select'
  const scrolls = !drawing && view.zoom === 1 // a finger on the photo may scroll the page
  const hovered = ordered.find((r) => r.id === hover && r.id !== selected)

  const click = (e) => {
    if (busy) return
    const at = pointer()
    if (!at) return
    if (tool === 'select') {
      if (!e.target.getAttr('regionId') && !e.target.getAttr('handle')) onSelect?.(null)
      return
    }
    if (tool === 'rect') return
    if (tool === 'draw' && draft?.length >= 3 && Math.hypot(at[0] - draft[0][0], at[1] - draft[0][1]) < px(14)) onClose?.()
    else onPoint?.(at, e.evt)
  }

  const endBox = () => {
    if (!box) return
    const pts = rectFrom(box.from, box.to)
    setBox(null)
    if (pts[1][0] - pts[0][0] > 8 && pts[2][1] - pts[1][1] > 8) onRect?.(pts)
  }

  const movePoint = (index, x, y) => {
    const points = activePoints.map((q, i) => (i === index ? [round(x), round(y)] : q))
    setLive({ id: active.id, points })
    return points
  }
  const commit = async (points) => {
    try { await onPolygon(active, points) } finally { setLive(null) }
  }

  // The name of the section under the pointer, kept inside the photo area
  const tip = hovered && (() => {
    const [x0, y0, x1, y1] = bounds(hovered.polygon)
    const at = (v, origin, shift, edge, max) => Math.min(max - edge, Math.max(edge, origin + shift + v * scale))
    return { left: at((x0 + x1) / 2, left, view.x, 90, room.w), top: at((y0 + y1) / 2, top, view.y, 24, room.h) }
  })()

  return (
    <div
      ref={holder} role="group" aria-label={label} className="absolute inset-0"
      style={{ cursor: busy ? 'progress' : drawing ? 'crosshair' : hover ? 'pointer' : view.zoom > 1 ? 'grab' : 'default' }}
    >
      {size && (
        <Stage
          ref={stage} width={size.w} height={size.h} onClick={click} onTap={click}
          onWheel={(e) => {
            if (!e.evt.ctrlKey && !e.evt.metaKey) return
            e.evt.preventDefault()
            zoomTo(view.zoom * (e.evt.deltaY < 0 ? 1.18 : 1 / 1.18), stage.current.getPointerPosition())
          }}
          onPointerDown={(e) => {
            if (tool !== 'rect' || busy) return
            // Keep following the pointer when it leaves the photo
            e.evt.target.setPointerCapture?.(e.evt.pointerId)
            const at = pointer()
            if (at) setBox({ from: at, to: at })
          }}
          onPointerMove={() => { if (box) setBox({ ...box, to: pointer() }) }}
          onPointerUp={endBox} onPointerCancel={() => setBox(null)}
        >
          <Layer>
            <Group
              x={left + view.x} y={top + view.y} scaleX={scale} scaleY={scale}
              draggable={!drawing && view.zoom > 1}
              onDragEnd={(e) => {
                if (e.target !== e.currentTarget) return
                const next = place(e.target.x() - left, e.target.y() - top, view.zoom)
                e.target.position({ x: left + next.x, y: top + next.y })
                setView(next)
              }}
            >
              {photo && <KonvaImage image={photo} width={image.width} height={image.height} preventDefault={!scrolls} />}
              {ordered.map((r) => {
                const points = live?.id === r.id ? live.points : r.polygon
                const on = r.id === selected || (!selected && lit.includes(r.id))
                const opening = isOpening(r.type)
                return (
                  <Line
                    key={r.id} regionId={r.id} points={flat(points)} closed fillEnabled fill={INK} listening={!drawing} preventDefault={!scrolls}
                    stroke={on ? SUN : opening ? 'rgba(255,255,255,.75)' : '#ffffff'} strokeWidth={px(on ? 3 : 2)} lineJoin="round"
                    sceneFunc={(ctx, shape) => {
                      trace(ctx, points)
                      ctx.save()
                      ctx.fillStyle = on ? 'rgba(255,240,131,.26)' : opening ? `rgba(34,34,34,${hover === r.id ? 0.62 : 0.45})` : `rgba(255,255,255,${hover === r.id ? 0.22 : 0.001})`
                      ctx.fill()
                      ctx.strokeStyle = 'rgba(34,34,34,.4)' // keeps the white line readable on a white wall
                      ctx.lineWidth = px(on ? 5.5 : 4)
                      ctx.stroke()
                      ctx.restore()
                      ctx.strokeShape(shape)
                    }}
                    // Without this Konva reuses sceneFunc, whose own colours break finding the clicked section
                    hitFunc={(ctx, shape) => { trace(ctx, points); ctx.fillStrokeShape(shape) }}
                    onClick={() => { if (!drawing) onSelect?.(r.id) }} onTap={() => { if (!drawing) onSelect?.(r.id) }}
                    onMouseEnter={() => setHover(r.id)} onMouseLeave={() => setHover(null)}
                  />
                )
              })}

              {active && activePoints.map((q, i) => {
                const next = activePoints[(i + 1) % activePoints.length]
                if (Math.hypot(next[0] - q[0], next[1] - q[1]) < px(34)) return null
                const mid = [round((q[0] + next[0]) / 2), round((q[1] + next[1]) / 2)]
                const insert = () => commit([...activePoints.slice(0, i + 1), mid, ...activePoints.slice(i + 1)])
                return <Circle key={`m${i}`} handle x={mid[0]} y={mid[1]} radius={px(4.5)} hitStrokeWidth={px(16)} fill={INK} stroke="#fff" strokeWidth={px(1.5)} onClick={insert} onTap={insert} />
              })}
              {active && activePoints.map((q, i) => {
                const drop = () => { if (activePoints.length > 3) commit(activePoints.filter((_, j) => j !== i)) }
                return (
                  <Circle
                    key={`p${i}`} handle x={q[0]} y={q[1]} radius={px(7)} hitStrokeWidth={px(18)} fill="#fff" stroke={INK} strokeWidth={px(2.5)} draggable
                    dragBoundFunc={(pos) => ({
                      x: Math.min(left + view.x + image.width * scale, Math.max(left + view.x, pos.x)),
                      y: Math.min(top + view.y + image.height * scale, Math.max(top + view.y, pos.y)),
                    })}
                    onDragMove={(e) => { e.cancelBubble = true; movePoint(i, e.target.x(), e.target.y()) }}
                    onDragEnd={(e) => { e.cancelBubble = true; commit(movePoint(i, e.target.x(), e.target.y())) }}
                    onDblClick={drop} onDblTap={drop}
                  />
                )
              })}

              {box && <Line points={flat(rectFrom(box.from, box.to))} closed stroke={SUN} strokeWidth={px(3)} fill="rgba(255,240,131,.26)" listening={false} />}
              {draft?.length > 0 && (
                <Group listening={false}>
                  <Line points={flat(draft)} closed={tool !== 'draw'} stroke="rgba(34,34,34,.6)" strokeWidth={px(6)} lineJoin="round" />
                  <Line points={flat(draft)} closed={tool !== 'draw'} stroke={SUN} strokeWidth={px(3)} lineJoin="round" fill={tool === 'draw' ? undefined : 'rgba(255,240,131,.3)'} />
                  {tool === 'draw' && draft.map((q, i) => <Circle key={i} x={q[0]} y={q[1]} radius={px(i === 0 ? 8 : 5)} fill={i === 0 ? SUN : '#fff'} stroke={INK} strokeWidth={px(2)} />)}
                </Group>
              )}
              {marks.length > 1 && (
                <Group listening={false}>
                  <Line points={flat(marks)} closed={marks.length === 4} stroke="rgba(34,34,34,.6)" strokeWidth={px(6)} />
                  <Line points={flat(marks)} closed={marks.length === 4} stroke={SUN} strokeWidth={px(3)} />
                </Group>
              )}
              {marks.map((q, i) => (
                <Circle
                  key={`k${i}`} handle x={q[0]} y={q[1]} radius={px(9)} hitStrokeWidth={px(16)} fill={SUN} stroke={INK} strokeWidth={px(2.5)} draggable={Boolean(onMark)}
                  onDragMove={(e) => { e.cancelBubble = true; onMark(i, [e.target.x(), e.target.y()]) }} onDragEnd={(e) => { e.cancelBubble = true }}
                />
              ))}
              {!photo && <Rect width={image.width} height={image.height} fill="#ecebe8" listening={false} />}
            </Group>
          </Layer>
        </Stage>
      )}
      {tip && <span aria-hidden className="tag pointer-events-none absolute -translate-1/2" style={tip}>{hovered.name}</span>}
      <div role="group" aria-label="Zoom" className="absolute top-3 right-3 flex rounded-xl bg-white p-0.5 lg:top-6 lg:right-6">
        {view.zoom > 1 && <IconButton icon={Maximize} label="Show the whole photo" onClick={() => zoomTo(1)} />}
        <IconButton icon={Minus} label="Zoom out" onClick={() => zoomTo(view.zoom / 1.5)} disabled={view.zoom <= 1} />
        <IconButton icon={Plus} label="Zoom in" onClick={() => zoomTo(view.zoom * 1.5)} disabled={view.zoom >= 8} />
      </div>
      {busy && <StageTag>{busy}</StageTag>}
    </div>
  )
}
