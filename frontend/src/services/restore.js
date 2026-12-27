import { api } from './api.js'

const RATES = ['material_rate', 'labour_rate', 'coverage', 'coats', 'wastage_pct', 'tile_width_ft', 'tile_height_ft']

/** Bring back a deleted section: its outline, typed sizes, and its material and rates in every design. */
export async function restoreSection(project, r) {
  const added = await api.addRegions(project.id, [{ type: r.type, polygon: r.polygon, name: r.name, source: r.source, confidence: r.confidence }])
  const region_id = added.regions.at(-1).id
  if (r.confirmed) await api.updateRegion(project.id, region_id, { confirmed: true })
  return restoreDetails(project, r, region_id)
}

/** Take back a change of type. The change also cleared the typed sizes, and any material that no longer fitted. */
export async function restoreType(project, r) {
  await api.updateRegion(project.id, r.id, { type: r.type, name: r.name })
  return restoreDetails(project, r, r.id)
}

/** The typed sizes, and the materials and rates in every design, as they were in `project`. */
async function restoreDetails(project, r, region_id) {
  if (Object.keys(r.measurement).length) await api.saveMeasurements(project.id, { regions: [{ region_id, ...r.measurement }] })
  for (const design of project.designs) {
    const a = design.assignments.find((x) => x.region_id === r.id)
    if (!a) continue
    let next
    try {
      next = await api.assign(project.id, { design_id: design.id, region_ids: [region_id], material_id: a.material_id, color: a.color })
    } catch (e) {
      if (e.status === 404) continue // the user's own material was deleted since
      throw e
    }
    if (a.rates_edited) {
      const copy = next.designs.find((d) => d.id === design.id).assignments.find((x) => x.region_id === region_id)
      await api.updateAssignment(project.id, copy.id, Object.fromEntries(RATES.map((k) => [k, a[k]])))
    }
  }
  return api.project(project.id)
}
