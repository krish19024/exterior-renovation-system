import { Maximize, ZoomIn, ZoomOut } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Circle, Group, Image as KonvaImage, Layer, Line, Rect, Stage, Text } from 'react-konva'

import { REGION_STYLE } from '../services/format.js'
import { IconButton } from './ui.jsx'

const flat = (pts) => pts.flat()
const trace = (ctx, pts) => {
  ctx.beginPath()
  pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)))
  ctx.closePath()
}
const centre = (pts) => {
  const xs = pts.map((q) => q[0]), ys = pts.map((q) => q[1])
  return [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2]
}
const boxArea = (pts) => {
  const xs = pts.map((q) => q[0]), ys = pts.map((q) => q[1])
  return (Math.max(...xs) - Math.min(...xs)) * (Math.max(...ys) - Math.min(...ys))
}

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
 * The photo with its regions on top. All points in and out are photo pixels.
 *
 * tool: 'select' picks and edits regions, 'rect' drags a box, anything else reports clicks through onPoint.
 */
export default function PhotoCanvas({
  image, regions = [], selected = [], tool = 'select', editable = false, draft, marks = [], fillFor,
  onSelect, onPoint, onRect, onClose, onPolygon, onMark, busy, label = 'House photo with marked sections',
}) {
  const holder = useRef(null)
  const stage = useRef(null)
  const [size, setSize] = useState({ w: 800, h: 600 })
  const [view, setView] = useState({ zoom: 1, x: 0, y: 0 })
  const [hover, setHover] = useState(null)
  const [box, setBox] = useState(null)
  const [live, setLive] = useState(null) // outline being dragged: { id, points }
  const photo = useImage(image.url)

  useEffect(() => {
    const el = holder.current
    const measure = () => {
      const w = el.clientWidth
      setSize({ w, h: Math.min((w * image.height) / image.width, Math.max(340, window.innerHeight - 330)) })
    }
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(el)
    return () => observer.disconnect()
  }, [image.width, image.height])

  const fit = Math.min(size.w / image.width, size.h / image.height)
  const scale = fit * view.zoom
  const left = (size.w - image.width * fit) / 2
  const top = (size.h - image.height * fit) / 2
  const px = (n) => n / scale // constant size on screen at any zoom

  const place = (x, y, zoom) => {
    const w = image.width * fit * zoom, h = image.height * fit * zoom
    const clamp = (v, content, room, origin) => (content <= room
      ? (room - content) / 2 - origin
      : Math.min(-origin, Math.max(room - content - origin, v)))
    return { zoom, x: clamp(x, w, size.w, left), y: clamp(y, h, size.h, top) }
  }
  const zoomTo = (next, at = { x: size.w / 2, y: size.h / 2 }) => {
    const zoom = Math.min(6, Math.max(1, next))
    const k = zoom / view.zoom
    setView(place(at.x - left - (at.x - left - view.x) * k, at.y - top - (at.y - top - view.y) * k, zoom))
  }

  const pointer = () => {
    const at = stage.current?.getPointerPosition()
    if (!at) return null
    return [
      Math.min(image.width, Math.max(0, (at.x - left - view.x) / scale)),
      Math.min(image.height, Math.max(0, (at.y - top - view.y) / scale)),
    ].map((v) => Math.round(v * 10) / 10)
  }

  // Big regions first, so a window inside a wall can still be clicked
  const ordered = useMemo(() => [...regions].sort((a, b) => boxArea(b.polygon) - boxArea(a.polygon)), [regions])
  const active = editable && tool === 'select' && selected.length === 1 ? regions.find((r) => r.id === selected[0]) : null
  const activePoints = active && (live?.id === active.id ? live.points : active.polygon)
  const drawing = tool !== 'select'
  const scrolls = !drawing && view.zoom === 1 // a finger on the photo may scroll the page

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

  const rectFrom = (a, b) => {
    const [x0, x1] = [Math.min(a[0], b[0]), Math.max(a[0], b[0])]
    const [y0, y1] = [Math.min(a[1], b[1]), Math.max(a[1], b[1])]
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
  }
  const endBox = () => {
    if (!box) return
    const pts = rectFrom(box.from, box.to)
    setBox(null)
    if (pts[1][0] - pts[0][0] > 8 && pts[2][1] - pts[1][1] > 8) onRect?.(pts)
  }

  const movePoint = (index, x, y) => {
    const points = activePoints.map((q, i) => (i === index ? [Math.round(x * 10) / 10, Math.round(y * 10) / 10] : q))
    setLive({ id: active.id, points })
    return points
  }
  const commit = async (points) => {
    try { await onPolygon(active, points) } finally { setLive(null) }
  }

  return (
    <div
      ref={holder} role="group" aria-label={label}
      className="relative overflow-hidden rounded-xl bg-[#222222]"
      style={{ height: size.h, cursor: busy ? 'progress' : drawing ? 'crosshair' : hover ? 'pointer' : view.zoom > 1 ? 'grab' : 'default' }}
    >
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
            {photo ? <KonvaImage image={photo} width={image.width} height={image.height} preventDefault={!scrolls} /> : <Rect width={image.width} height={image.height} fill="#3a3a3a" />}
            {ordered.map((r) => {
              const points = live?.id === r.id ? live.points : r.polygon
              const color = REGION_STYLE[r.type].color
              const on = selected.includes(r.id)
              const fill = fillFor?.(r)
              return (
                <Line
                  key={r.id} regionId={r.id} points={flat(points)} closed
                  fill={fill ?? color} opacity={fill ? 1 : undefined}
                  fillEnabled
                  stroke={on ? '#ffffff' : color} strokeWidth={px(on ? 3 : 2)}
                  dash={r.confirmed === false && !on ? [px(7), px(4)] : undefined}
                  shadowEnabled={false}
                  listening={!drawing}
                  sceneFunc={(ctx, shape) => {
                    trace(ctx, points)
                    ctx.save()
                    ctx.globalAlpha = fill ? 0.62 : on ? 0.42 : hover === r.id ? 0.36 : 0.22
                    ctx.fillStyle = fill ?? color
                    ctx.fill()
                    ctx.restore()
                    if (on) {
                      ctx.save()
                      ctx.strokeStyle = '#222222'
                      ctx.lineWidth = px(6)
                      ctx.stroke()
                      ctx.restore()
                    }
                    ctx.strokeShape(shape)
                  }}
                  // Without this Konva reuses sceneFunc, whose own colours break finding the clicked section
                  hitFunc={(ctx, shape) => { trace(ctx, points); ctx.fillStrokeShape(shape) }}
                  preventDefault={!scrolls}
                  onClick={(e) => { if (!drawing) onSelect?.(r.id, e.evt.shiftKey || e.evt.ctrlKey) }}
                  onTap={() => { if (!drawing) onSelect?.(r.id, false) }}
                  onMouseEnter={() => setHover(r.id)} onMouseLeave={() => setHover(null)}
                />
              )
            })}
            {ordered.filter((r) => selected.includes(r.id) || hover === r.id).map((r) => {
              const [x, y] = centre(live?.id === r.id ? live.points : r.polygon)
              const text = `${r.code}  ${r.name}`
              const w = text.length * 7.2 + 16
              return (
                <Group key={r.id} x={x} y={y} scaleX={1 / scale} scaleY={1 / scale} listening={false}>
                  <Rect x={-w / 2} y={-13} width={w} height={26} cornerRadius={5} fill="#222222" opacity={0.86} />
                  <Text x={-w / 2} y={-13} width={w} height={26} align="center" verticalAlign="middle" text={text} fill="#fff" fontSize={13} fontFamily="Inter Tight Variable" />
                </Group>
              )
            })}

            {active && activePoints.map((q, i) => {
              const next = activePoints[(i + 1) % activePoints.length]
              const mid = [(q[0] + next[0]) / 2, (q[1] + next[1]) / 2]
              if (Math.hypot(next[0] - q[0], next[1] - q[1]) < px(34)) return null
              const insert = () => commit([...activePoints.slice(0, i + 1), mid, ...activePoints.slice(i + 1)])
              return <Circle key={`m${i}`} handle x={mid[0]} y={mid[1]} radius={px(5)} hitStrokeWidth={px(12)} fill="#222222" stroke="#fff" strokeWidth={px(1.5)} opacity={0.75} onClick={insert} onTap={insert} />
            })}
            {active && activePoints.map((q, i) => {
              const drop = () => { if (activePoints.length > 3) commit(activePoints.filter((_, j) => j !== i)) }
              return (
                <Circle
                  key={`p${i}`} handle x={q[0]} y={q[1]} radius={px(7)} hitStrokeWidth={px(14)} fill="#fff" stroke="#222222" strokeWidth={px(3)} draggable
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

            {box && <Line points={flat(rectFrom(box.from, box.to))} closed stroke="#f2b233" strokeWidth={px(2.5)} fill="rgba(242,178,51,.25)" listening={false} />}
            {draft?.length > 0 && (
              <Group listening={false}>
                <Line points={flat(draft)} closed={tool !== 'draw'} stroke="#222222" strokeWidth={px(5)} />
                <Line points={flat(draft)} closed={tool !== 'draw'} stroke="#f2b233" strokeWidth={px(2.5)} fill={tool === 'draw' ? undefined : 'rgba(242,178,51,.35)'} />
                {tool === 'draw' && draft.map((q, i) => <Circle key={i} x={q[0]} y={q[1]} radius={px(i === 0 ? 8 : 5)} fill={i === 0 ? '#f2b233' : '#fff'} stroke="#222222" strokeWidth={px(2)} />)}
              </Group>
            )}
            {marks.length > 1 && (
              <Group listening={false}>
                <Line points={flat(marks)} closed={marks.length === 4} stroke="#222222" strokeWidth={px(6)} />
                <Line points={flat(marks)} closed={marks.length === 4} stroke="#f2b233" strokeWidth={px(3)} />
              </Group>
            )}
            {marks.map((q, i) => (
              <Circle
                key={`k${i}`} handle x={q[0]} y={q[1]} radius={px(8)} hitStrokeWidth={px(14)} fill="#f2b233" stroke="#222222" strokeWidth={px(2.5)}
                draggable={Boolean(onMark)}
                onDragMove={(e) => { e.cancelBubble = true; onMark(i, [e.target.x(), e.target.y()]) }}
                onDragEnd={(e) => { e.cancelBubble = true }}
              />
            ))}
          </Group>
        </Layer>
      </Stage>
      <div className="absolute right-3 bottom-3 flex rounded-lg bg-white p-1 shadow-md">
        <IconButton icon={ZoomOut} label="Zoom out" onClick={() => zoomTo(view.zoom / 1.4)} disabled={view.zoom <= 1} />
        <IconButton icon={ZoomIn} label="Zoom in" onClick={() => zoomTo(view.zoom * 1.4)} disabled={view.zoom >= 6} />
        <IconButton icon={Maximize} label="Fit photo" onClick={() => zoomTo(1)} disabled={view.zoom === 1} />
      </div>
      {busy && (
        <div role="status" className="absolute inset-0 flex items-center justify-center bg-ink/35">
          <span className="rounded-lg bg-white px-4 py-2.5 font-medium shadow-lg">{busy}</span>
        </div>
      )}
    </div>
  )
}
