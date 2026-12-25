import { Download } from 'lucide-react'
import { useEffect, useState } from 'react'

import { Button, Loading, Notice, useToast } from '../components/ui.jsx'
import { api } from '../services/api.js'
import { inr, num } from '../services/format.js'
import { CategoryTotals } from './EstimateStep.jsx'

export default function ReportStep({ project, act }) {
  const toast = useToast()
  const design = project.designs.find((d) => d.id === project.active_design_id)
  const [estimate, setEstimate] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  // Same rule as the PDF, so both always show the same picture
  const needsRender = !design.image_url || design.stale

  useEffect(() => {
    let live = true
    const prepare = async () => {
      if (needsRender) await act(() => api.redesign(project.id, design.id, 'overlay'))
      // Through act, so an edit that is still being saved is counted
      const e = await act(() => api.estimate(project.id, design.id))
      if (!live) return
      if (e) setEstimate(e)
      else setError('The report could not be prepared. Reload the page to try again.')
    }
    prepare()
    return () => { live = false }
    // Runs once per design. needsRender turns false by itself after rendering
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [project.id, design.id])

  const download = async () => {
    setBusy(true)
    try {
      const url = URL.createObjectURL(await api.report(project.id, design.id))
      const a = document.createElement('a')
      a.href = url
      a.download = `${project.name.replace(/[^a-z0-9]+/gi, '-').replace(/^-|-$/g, '').toLowerCase() || 'project'}-renovation-report.pdf`
      a.click()
      setTimeout(() => URL.revokeObjectURL(url), 10000)
      toast.good('Report downloaded.')
    } catch (e) { toast.bad(e) }
    setBusy(false)
  }

  if (error) return <Notice kind="bad">{error}</Notice>
  if (!estimate) return <Loading>Preparing the report</Loading>
  const s = estimate.measurements.summary

  return (
    <div className="grid items-start gap-8 lg:grid-cols-[1fr_340px]">
      <div className="min-w-0 space-y-12">
        <div className="grid gap-3 sm:grid-cols-2">
          {[['Original', project.image.url], ['Redesigned (conceptual preview)', design.image_url]].map(([t, src]) => <figure key={t}><img src={src} alt={t} className="aspect-[4/3] w-full rounded-xl object-cover" /><figcaption className="mt-1.5 text-sm font-medium">{t}</figcaption></figure>)}
        </div>
        <section>
          <h2 className="mb-4 text-2xl">Materials and quantities</h2>
          <div className="panel relative overflow-x-auto">
            <table className="w-full min-w-[640px]">
              <thead><tr className="border-b border-line text-left text-sm text-muted">{['Section', 'Material', 'Net size', 'Required', 'Cost'].map((h, i) => <th key={h} scope="col" className={`px-3 py-2 font-semibold ${i > 1 ? 'text-right' : ''}`}>{h}</th>)}</tr></thead>
              <tbody className="divide-y divide-line">
                {estimate.lines.map((x) => (
                  <tr key={x.assignment_id}>
                    <td className="px-3 py-2.5 font-medium">{x.region_name}</td>
                    <td className="px-3 py-2.5"><span className="mr-2 inline-block size-3.5 rounded-sm border border-ink/25 align-[-2px]" style={{ background: x.color }} />{x.material_name}</td>
                    <td className="px-3 py-2.5 text-right">{num(x.measure)} {x.measure_unit}</td>
                    <td className="px-3 py-2.5 text-right">{num(x.quantity.final)} {x.quantity.unit}</td>
                    <td className="px-3 py-2.5 text-right font-semibold">{inr(x.total_cost)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
        <section><h2 className="mb-4 text-2xl">Cost by category</h2><div className="panel relative overflow-x-auto"><CategoryTotals estimate={estimate} /></div></section>
      </div>
      <aside className="panel space-y-5 p-6 lg:sticky lg:top-4">
        <div><h2 className="text-xl">{project.name}</h2><p className="text-muted">{design.name}</p></div>
        <p className="text-5xl font-semibold tracking-tight tabular-nums">{inr(estimate.grand_total)}</p>
        <Button variant="primary" icon={Download} busy={busy} disabled={!estimate.lines.length} onClick={download} className="w-full">Download PDF report</Button>
        <dl className="grid grid-cols-2 gap-y-1.5 border-t border-line pt-4 text-sm">
          {[['Wall area', `${num(s.wall_area)} sq ft`], ['Balcony area', `${num(s.balcony_area)} sq ft`], ['Pillar area', `${num(s.pillar_area)} sq ft`], ['Railing length', `${num(s.railing_length)} ft`]].map(([k, v]) => <div key={k} className="contents"><dt className="text-muted">{k}</dt><dd className="text-right font-medium">{v}</dd></div>)}
        </dl>
        {estimate.warnings.map((w) => <Notice key={w} kind="warn">{w}</Notice>)}
        <p className="text-sm text-muted">Use this to talk to contractors. It is an advisory estimate, not a quotation or an engineering document.</p>
      </aside>
    </div>
  )
}
