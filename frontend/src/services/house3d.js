import {
  BufferGeometry, Color, ColorManagement, DataTexture, Float32BufferAttribute, LinearFilter, LinearMipmapLinearFilter, LinearSRGBColorSpace, Mesh,
  NoColorSpace, PerspectiveCamera, RedFormat, Scene, ShaderMaterial, TextureLoader, Vector3, WebGLRenderer,
} from 'three'
import { LineMaterial } from 'three/addons/lines/LineMaterial.js'
import { LineSegments2 } from 'three/addons/lines/LineSegments2.js'
import { LineSegmentsGeometry } from 'three/addons/lines/LineSegmentsGeometry.js'

// Photos keep the colours they have on the rest of the page
ColorManagement.enabled = false

// The depth model says what is nearer, not how far away it is. These two set how deep the scene looks
const FAR = 3.2
const HALF_WIDTH = Math.tan((30 * Math.PI) / 180)
const RAD = Math.PI / 180
const GAP_TURN = Math.tan(10 * RAD) // how far the view usually turns when it looks behind something

const VERTEX = /* glsl */ `
  attribute float aNear;
  varying vec2 vUv;
  varying float vNear;
  varying vec3 vNormalView;
  void main() {
    vUv = uv;
    vNear = aNear;
    vNormalView = normal;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }`

const FRAGMENT = /* glsl */ `
  uniform sampler2D uFrom, uTo, uDepth;
  uniform float uSweep, uGlow, uClay;
  uniform vec4 uFade; // left, right, bottom, top: share of the photo that melts into the page
  uniform vec3 uPage;
  varying vec2 vUv;
  varying float vNear;
  varying vec3 vNormalView;

  void main() {
    vec3 old = texture2D(uFrom, vUv).rgb;

    // Plaster model: the shape from the depth map, the fine lines from the photo
    if (uClay > 0.0) {
      vec3 n = normalize(vNormalView);
      float light = 0.60 + 0.44 * max(dot(n, normalize(vec3(-0.55, 0.62, 0.72))), 0.0);
      float line = dot(old - texture2D(uFrom, vUv, 4.0).rgb, vec3(0.333));
      float inside = mix(0.84, 1.0, smoothstep(0.12, 0.55, vNear));
      vec3 clay = vec3(0.985, 0.975, 0.955) * clamp(light * inside + line * 0.75, 0.0, 1.0);
      old = mix(old, clay, uClay);
    }

    // The new picture arrives from the nearest point to the farthest
    float at = 1.08 - uSweep * 1.16;
    vec3 color = mix(old, texture2D(uTo, vUv).rgb, smoothstep(at - 0.012, at + 0.012, vNear));
    float width = clamp(fwidth(vNear) * 1.6, 0.0015, 0.02);
    color = mix(color, vec3(1.0, 0.941, 0.514), uGlow * (1.0 - smoothstep(width * 0.5, width, abs(vNear - at))));

    float keep = smoothstep(0.012, 0.05, texture2D(uDepth, vUv).r);
    vec4 edge = smoothstep(vec4(0.0), max(uFade, vec4(1e-4)), vec4(vUv.x, 1.0 - vUv.x, vUv.y, 1.0 - vUv.y));
    keep *= edge.x * edge.y * edge.z * edge.w;
    if (keep < 0.004) discard;
    gl_FragColor = vec4(mix(uPage, color, keep), 1.0);
  }`

const SKY = 0.04

/**
 * Give every sky point the depth of the nearest house point. The sky itself is cut away in the picture, so what is left
 * is a clean edge: without this the roof line would stretch into the distance when the house turns. The last pixels of
 * the house count as sky here, because the model blurs them.
 */
function behindSky(near, width) {
  const out = Float32Array.from(near)
  const spread = (from, take) => {
    const pass = (start, end, step, around) => {
      for (let i = start; i !== end; i += step) {
        if (!from[i]) continue
        const x = i % width
        for (const [dx, dy] of around) {
          const k = i + dx + dy * width
          if (x + dx < 0 || x + dx >= width || k < 0 || k >= from.length || from[k] + 1 >= from[i]) continue
          from[i] = from[k] + 1
          take?.(i, k)
        }
      }
    }
    pass(0, from.length, 1, [[-1, 0], [0, -1], [-1, -1], [1, -1]])
    pass(from.length - 1, -1, -1, [[1, 0], [0, 1], [1, 1], [-1, 1]])
    return from
  }
  const toSky = spread(Float32Array.from(near, (v) => (v < SKY ? 0 : 1e9)))
  spread(toSky.map((steps) => (steps < 5 ? 1e9 : 0)), (i, k) => { out[i] = out[k] })
  return out
}

/** The map comes as a PNG with the high byte in red and the low byte in green, 0 far to 65532 near. */
async function readDepth(url) {
  const reply = await fetch(url, { credentials: 'same-origin' })
  if (!reply.ok) throw new Error((await reply.json().catch(() => null))?.detail ?? 'The 3D view could not be loaded.')
  const bitmap = await createImageBitmap(await reply.blob(), { colorSpaceConversion: 'none', premultiplyAlpha: 'none' })
  const { width, height } = bitmap
  const canvas = Object.assign(document.createElement('canvas'), { width, height })
  const context = canvas.getContext('2d', { willReadFrequently: true })
  context.drawImage(bitmap, 0, 0)
  const { data } = context.getImageData(0, 0, width, height)
  const near = new Float32Array(width * height)
  for (let i = 0; i < near.length; i++) near[i] = (data[4 * i] * 256 + data[4 * i + 1]) / 65532
  const solid = behindSky(near, width)
  const at = (u, v) => {
    const x = Math.min(Math.max(u * width - 0.5, 0), width - 1.001)
    const y = Math.min(Math.max(v * height - 0.5, 0), height - 1.001)
    const i = Math.floor(y) * width + Math.floor(x)
    const [fx, fy] = [x % 1, y % 1]
    const [p, q, r, s] = [solid[i], solid[i + 1], solid[i + width], solid[i + width + 1]]
    // On an edge take the nearest point: a value between a pillar and the wall behind it belongs to neither
    if (Math.max(p, q, r, s) - Math.min(p, q, r, s) > 0.03) return [p, q, r, s][Math.round(fy) * 2 + Math.round(fx)]
    return (p * (1 - fx) + q * fx) * (1 - fy) + (r * (1 - fx) + s * fx) * fy
  }
  return { near, width, height, at }
}

const distance = (near) => 1 / (1 / FAR + near * (1 - 1 / FAR))

/** The photo as a surface in space. Seen from where the photo was taken it is the photo, to the pixel. */
function relief(depth, ratio, columns) {
  const rows = Math.round(columns / ratio)
  const [w, h] = [columns + 1, rows + 1]
  const clampX = (i) => Math.min(Math.max(i, 0), columns)
  const clampY = (j) => Math.min(Math.max(j, 0), rows)
  const position = []
  const uv = []
  const near = []
  for (let j = 0; j < h; j++) {
    for (let i = 0; i < w; i++) {
      const [u, v] = [i / columns, j / rows]
      const n = depth.at(u, v)
      const z = distance(n)
      near.push(n)
      position.push((u - 0.5) * 2 * HALF_WIDTH * z, ((0.5 - v) * 2 * HALF_WIDTH * z) / ratio, -z)
      uv.push(u, 1 - v)
    }
  }
  const normal = []
  const [a, b, c, d] = [new Vector3(), new Vector3(), new Vector3(), new Vector3()]
  const point = (i, j, target) => target.fromArray(position, (clampY(j) * w + clampX(i)) * 3)
  for (let j = 0; j < h; j++) {
    for (let i = 0; i < w; i++) {
      point(i + 2, j, a).sub(point(i - 2, j, c))
      point(i, j - 2, b).sub(point(i, j + 2, d))
      normal.push(...a.cross(b).normalize().toArray())
    }
  }

  const index = []
  let gaps = 0
  for (let j = 0; j < rows; j++) {
    for (let i = 0; i < columns; i++) {
      const corners = [j * w + i, (j + 1) * w + i, j * w + i + 1, (j + 1) * w + i + 1]
      const far = corners.reduce((x, y) => (near[y] < near[x] ? y : x))
      const close = corners.reduce((x, y) => (near[y] > near[x] ? y : x))
      let [p, q, r, s] = corners
      if (distance(near[far]) > distance(near[close]) * 1.045) {
        // A gap opens here when the house turns. Carry on with what is behind, mirrored: it looks like more of the same wall
        const [fi, fj, ci, cj] = [far % w, Math.floor(far / w), close % w, Math.floor(close / w)]
        gaps++
        const [du, dv] = [Math.sign(fi - ci), Math.sign(fj - cj)]
        const take = clampY(fj + 3 * dv) * w + clampX(fi + 3 * du)
        const [zf, zc] = [distance(near[far]), distance(near[close])]
        const shown = ((zf - zc) * GAP_TURN) / (2 * HALF_WIDTH * zf)
        const first = near.length
        for (const k of corners) {
          position.push(position[3 * k], position[3 * k + 1], position[3 * k + 2])
          const t = (shown * (zf - distance(near[k]))) / (zf - zc)
          uv.push(
            uv[2 * take] + (du ? du * t : uv[2 * k] - uv[2 * far]),
            uv[2 * take + 1] - (dv ? dv * t * ratio : uv[2 * far + 1] - uv[2 * k + 1]),
          )
          normal.push(normal[3 * take], normal[3 * take + 1], normal[3 * take + 2])
          near.push(near[take])
        }
        [p, q, r, s] = [first, first + 1, first + 2, first + 3]
      }
      index.push(p, q, r, r, q, s)
    }
  }
  const geometry = new BufferGeometry()
  geometry.setAttribute('position', new Float32BufferAttribute(position, 3))
  geometry.setAttribute('normal', new Float32BufferAttribute(normal, 3))
  geometry.setAttribute('uv', new Float32BufferAttribute(uv, 2))
  geometry.setAttribute('aNear', new Float32BufferAttribute(near, 1))
  geometry.setIndex(index)
  geometry.userData.gaps = gaps / rows
  return geometry
}

/** Outlines on the plane of their own section. Pieces are ordered so that all outlines grow at the same time. */
function outlineGeometry(depth, ratio, outlines) {
  const pieces = []
  for (const { polygon, plane } of outlines) {
    const corners = polygon.map(([u, v], i) => [u, v, polygon[(i + 1) % polygon.length]])
    const lengths = corners.map(([u, v, [u2, v2]]) => Math.hypot(u2 - u, (v2 - v) / ratio))
    const total = lengths.reduce((x, y) => x + y, 0)
    let done = 0
    corners.forEach(([u, v, [u2, v2]], i) => {
      const steps = Math.max(1, Math.ceil(lengths[i] / 0.008))
      const place = (t) => {
        const [x, y] = [u + (u2 - u) * t, v + (v2 - v) * t]
        const near = plane ? plane[0] * x + plane[1] * y + plane[2] : depth.at(x, y)
        const z = distance(near) * 0.995
        return [(x - 0.5) * 2 * HALF_WIDTH * z, ((0.5 - y) * 2 * HALF_WIDTH * z) / ratio, -z]
      }
      for (let s = 0; s < steps; s++) pieces.push([(done + (lengths[i] * s) / steps) / total, ...place(s / steps), ...place((s + 1) / steps)])
      done += lengths[i]
    })
  }
  pieces.sort((p, q) => p[0] - q[0])
  return new LineSegmentsGeometry().setPositions(pieces.flatMap((p) => p.slice(1)))
}

const texture = (url, renderer) => new TextureLoader().loadAsync(url).then((t) => {
  t.colorSpace = NoColorSpace
  t.minFilter = LinearMipmapLinearFilter
  t.anisotropy = Math.min(4, renderer.capabilities.getMaxAnisotropy())
  renderer.initTexture(t) // on the graphics card before it is needed, so nothing stutters
  return t
})

export function supports3D() {
  try {
    return Boolean(document.createElement('canvas').getContext('webgl2'))
  } catch {
    return false
  }
}

/**
 * A photo of a house that can be looked at from the side.
 *
 * Change `view` and call `draw()`:
 *   turn, tilt   degrees away from where the photo was taken; `nudge` is added to `turn`
 *   sweep        0 the `from` picture, 1 the `to` picture; in between, near things have changed and far things have not
 *   glow         strength of the line where they change
 *   clay         0 photo, 1 plaster model (only the `from` side)
 *   lines, drawn strength of the outlines, and how much of each is drawn
 *   box          where the photo sits in the holder: { x, y, width } in pixels
 *
 * The sky is cut away, so the house stands on the page.
 */
export async function openHouse(holder, { depthUrl, ratio, from, to, outlines, fade = [0, 0, 0, 0], page = [1, 1, 1], columns = 400, onLost }) {
  const renderer = new WebGLRenderer({ antialias: true, powerPreference: 'low-power' })
  renderer.outputColorSpace = LinearSRGBColorSpace
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  renderer.setClearColor(new Color(...page), 1)
  const canvas = renderer.domElement
  canvas.setAttribute('aria-hidden', 'true')
  canvas.style.cssText = 'position:absolute;inset:0;width:100%;height:100%'

  let depth
  let pictures
  try {
    [depth, ...pictures] = await Promise.all([readDepth(depthUrl), texture(from, renderer), texture(to ?? from, renderer)])
  } catch (e) {
    renderer.dispose()
    throw e
  }
  const cache = new Map([[from, pictures[0]], [to ?? from, pictures[1]]])

  const mask = new DataTexture(Uint8Array.from(depth.near, (v) => Math.round(v * 255)), depth.width, depth.height, RedFormat)
  mask.minFilter = mask.magFilter = LinearFilter
  mask.flipY = true
  mask.needsUpdate = true

  const uniforms = {
    uFrom: { value: pictures[0] }, uTo: { value: pictures[1] }, uDepth: { value: mask },
    uSweep: { value: 0 }, uGlow: { value: 0 }, uClay: { value: 0 },
    uFade: { value: fade }, uPage: { value: page },
  }
  const house = new Mesh(relief(depth, ratio, columns), new ShaderMaterial({ vertexShader: VERTEX, fragmentShader: FRAGMENT, uniforms }))
  const scene = new Scene().add(house)
  let lines
  if (outlines) {
    lines = new LineSegments2(outlineGeometry(depth, ratio, outlines), new LineMaterial({ color: 0xfff083, linewidth: 3, transparent: true, depthTest: false }))
    lines.userData.count = lines.geometry.instanceCount
    lines.renderOrder = 1
    lines.frustumCulled = false
    scene.add(lines)
  }

  // Turn around the middle of the house, not around the road or the sky
  const seen = depth.near.filter((v, i) => v > 0.03 && i % 7 === 0).sort()
  const pivot = distance(seen[Math.floor(seen.length * 0.5)] ?? 0.5)

  const camera = new PerspectiveCamera()
  const view = { turn: 0, tilt: 0, nudge: 0, sweep: 0, glow: 0, clay: 0, lines: 1, drawn: 0, box: null }
  let size = { width: 1, height: 1 }
  let waiting = 0

  const paint = () => {
    waiting = 0
    const { width, height } = size
    const box = view.box ?? { x: 0, y: 0, width }
    // Tangent per pixel; the frustum is cut so that the photo lands exactly on its box
    const step = (2 * HALF_WIDTH) / box.width
    const near = 0.2
    const left = -HALF_WIDTH - box.x * step
    const top = HALF_WIDTH / ratio + box.y * step
    camera.projectionMatrix.makePerspective(left * near, (left + width * step) * near, top * near, (top - height * step) * near, near, 20)
    camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert()
    const [turn, tilt] = [(view.turn + view.nudge) * RAD, view.tilt * RAD]
    camera.position.set(pivot * Math.sin(turn) * Math.cos(tilt), pivot * Math.sin(tilt), pivot * Math.cos(turn) * Math.cos(tilt) - pivot)
    camera.lookAt(0, 0, -pivot)
    uniforms.uSweep.value = view.sweep
    uniforms.uGlow.value = view.glow
    uniforms.uClay.value = view.clay
    if (lines) {
      lines.visible = view.lines > 0.01 && view.drawn > 0
      lines.material.opacity = view.lines
      lines.geometry.instanceCount = Math.round(lines.userData.count * Math.min(view.drawn, 1))
    }
    renderer.render(scene, camera)
  }
  const draw = () => { waiting ||= requestAnimationFrame(paint) }

  const fit = () => {
    size = { width: holder.clientWidth, height: holder.clientHeight }
    if (!size.width || !size.height) return
    renderer.setSize(size.width, size.height, false)
    api.onResize?.(size)
    cancelAnimationFrame(waiting)
    paint() // in the same frame, because resizing clears the picture
  }
  const lost = (e) => { e.preventDefault(); onLost?.() }
  canvas.addEventListener('webglcontextlost', lost)

  const observer = new ResizeObserver(fit)
  const api = {
    view,
    draw,
    /** How many places tear open when the house turns, on average per row of the photo. Trees make many. */
    gaps: house.geometry.userData.gaps,
    onResize: null,
    /** Load a picture once; the next `show` with it is instant. */
    async picture(url) {
      if (!cache.has(url)) cache.set(url, await texture(url, renderer))
      return cache.get(url)
    },
    show(fromPicture, toPicture = fromPicture) {
      uniforms.uFrom.value = fromPicture
      uniforms.uTo.value = toPicture
    },
    start() {
      holder.append(canvas)
      observer.observe(holder)
      fit()
    },
    close() {
      cancelAnimationFrame(waiting)
      observer.disconnect()
      canvas.removeEventListener('webglcontextlost', lost)
      canvas.remove()
      for (const t of new Set([...cache.values(), mask])) t.dispose()
      house.geometry.dispose()
      house.material.dispose()
      lines?.geometry.dispose()
      lines?.material.dispose()
      renderer.dispose()
    },
  }
  return api
}
