import axios from 'axios'

const http = axios.create({ baseURL: '/api', withCredentials: true })

/** Every failure becomes an Error whose message can be shown to the user as it is. */
async function readError(error) {
  if (!error.response) return new Error('The server cannot be reached. Check your connection and try again.')
  let data = error.response.data
  if (data instanceof Blob) {
    try { data = JSON.parse(await data.text()) } catch { data = null }
  }
  const detail = data?.detail
  const e = new Error(
    typeof detail === 'string' ? detail
      : detail?.message ? [detail.message, detail.hint].filter(Boolean).join(' ')
        : 'Something went wrong on the server. Try again.',
  )
  e.status = error.response.status
  return e
}

http.interceptors.response.use((r) => r.data, async (error) => { throw await readError(error) })

const p = (id, rest = '') => `/projects/${id}${rest}`

export const api = {
  capabilities: () => http.get('/capabilities'),
  me: () => http.get('/auth/me'),
  guest: () => http.post('/auth/guest'),
  register: (body) => http.post('/auth/register', body),
  login: (body) => http.post('/auth/login', body),
  logout: () => http.post('/auth/logout'),

  projects: () => http.get('/projects'),
  project: (id) => http.get(p(id)),
  createProject: (body) => http.post('/projects', body),
  updateProject: (id, body) => http.put(p(id), body),
  deleteProject: (id) => http.delete(p(id)),
  uploadPhoto: (id, file, onProgress) => {
    const form = new FormData()
    form.append('file', file)
    form.append('project_id', id)
    return http.post('/projects/upload', form, {
      onUploadProgress: (e) => onProgress?.(e.total ? e.loaded / e.total : 0),
    })
  },

  addRegions: (id, regions) => http.post(p(id, '/regions'), { regions }),
  detectRegions: (id) => http.post(p(id, '/regions/detect')),
  segmentPoint: (id, points, labels) => http.post(p(id, '/regions/segment-point'), { points, labels }),
  confirmRegions: (id) => http.post(p(id, '/regions/confirm')),
  updateRegion: (id, rid, body) => http.put(p(id, `/regions/${rid}`), body),
  deleteRegion: (id, rid) => http.delete(p(id, `/regions/${rid}`)),

  materials: () => http.get('/materials'),
  createMaterial: (body) => http.post('/materials', body),
  updateMaterial: (mid, body) => http.put(`/materials/${mid}`, body),
  deleteMaterial: (mid) => http.delete(`/materials/${mid}`),

  createDesign: (id, body) => http.post(p(id, '/designs'), body),
  updateDesign: (id, did, body) => http.put(p(id, `/designs/${did}`), body),
  deleteDesign: (id, did) => http.delete(p(id, `/designs/${did}`)),
  assign: (id, body) => http.post(p(id, '/assignments'), body),
  updateAssignment: (id, aid, body) => http.put(p(id, `/assignments/${aid}`), body),
  removeAssignment: (id, aid) => http.delete(p(id, `/assignments/${aid}`)),
  redesign: (id, design_id, mode) => http.post(p(id, '/redesign'), { design_id, mode }, { timeout: 240000 }),

  measurements: (id) => http.get(p(id, '/measurements')),
  saveMeasurements: (id, body) => http.post(p(id, '/measurements'), body),
  estimate: (id, design_id) => http.post(p(id, '/estimation'), { design_id }),
  report: (id, design_id) => http.get(p(id, '/report'), { params: { design_id }, responseType: 'blob' }),
}
