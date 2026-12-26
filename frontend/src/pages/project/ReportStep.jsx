import { Download } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import BeforeAfter from '../../components/BeforeAfter.jsx'
import { StageTag } from '../../components/PhotoStage.jsx'
import { Button, Field, Notice, useToast } from '../../components/ui.jsx'
import Workspace from '../../components/Workspace.jsx'
import { api } from '../../services/api.js'
import { inr, num } from '../../services/format.js'

export default function ReportStep({ project, design, act, go }) {
  const toast = useToast()
  const [estimate, setEstimate] = useState(null)
  const [failed, setFailed] = useState(false)
  const [busy, setBusy] = useState(null)
  // Same rule as the PDF, so both always show the same picture
  const needsPicture = !design.image_url || design.stale
  const started = useRef(null)

  useEffect(() => {
    if (started.current === design.id) return
    started.current = design.id
    const prepare = async () => {
      if (needsPicture) await act(() => api.redesign(project.id, design.id, 'overlay'), { quiet: true })
      const e = await act(() => api.estimate(project.id, design.id), { quiet: true })
      setFailed(!e)
      if (e) setEstimate(e)
    }
    prepare()
  }, [act, project.id, design.id, needsPicture])

  const download = async () => {
    setBusy('Making the PDF')
    try {
      const url = URL.createObjectURL(await api.report(project.id, design.id))
      const a = document.createElement('a')
      a.href = url
      a.download = `${project.name.replace(/[^a-z0-9]+/gi, '-').replace(/^-|-$/g, '').toLowerCase() || 'project'}-renovation-report.pdf`
      a.click()
      setTimeout(() => URL.revokeObjectURL(url), 10000)
      toast.say('The PDF is in your downloads.')
    } catch (e) { toast.bad(e) }
    setBusy(null)
  }

  const { image } = project
  const s = estimate?.measurements.summary
  const sizes = s ? [['Walls', s.wall_area, 'sq ft'], ['Balconies', s.balcony_area, 'sq ft'], ['Pillars', s.pillar_area, 'sq ft'], ['Railings', s.railing_length, 'ft'], ['Stone, tiles and panels', estimate.cladding_area, 'sq ft']].filter(([, v]) => v > 0) : []

  return (
    <Workspace
      ratio={image.width / image.height}
      stage={design.image_url && !needsPicture
        ? <div className="frame"><BeforeAfter key={design.id} before={image.url} after={design.image_url} left="Today" right={`${design.name}, conceptual preview`} /></div>
        : <><div className="frame"><img src={image.url} alt="Your house" className="size-full" /></div><StageTag>Updating the picture</StageTag></>}
      action={<Button variant="primary" icon={Download} busy={busy} disabled={!estimate?.lines.length} onClick={download}>Download the PDF</Button>}
      back={<Button variant="quiet" onClick={() => go('cost')}>See every part and rate</Button>}
    >
      <div>
        <h2>Ready for your contractor</h2>
        <p className="price nums mt-4 text-[3.25rem]">{estimate ? inr(estimate.grand_total) : <span className="skeleton inline-block h-12 w-52" />}</p>
        <p className="mt-3 text-muted">Planning estimate, not a quotation</p>
      </div>
      {failed && <Notice kind="bad">The report could not be prepared. Reload the page to try again.</Notice>}
      {sizes.length > 0 && (
        <dl className="nums divide-y divide-line border-y border-line">
          {sizes.map(([k, v, unit]) => <div key={k} className="flex justify-between py-2.5"><dt className="text-muted">{k}</dt><dd className="font-semibold">{num(v)} {unit}</dd></div>)}
        </dl>
      )}
      {estimate?.lines.length > 0 && (
        <details className="text-[15px]">
          <summary className="underlined flex h-11 items-center font-medium">Materials and quantities</summary>
          <ul className="nums divide-y divide-line border-y border-line">
            {estimate.lines.map((x) => (
              <li key={x.assignment_id} className="py-2.5">
                <p className="flex justify-between gap-3"><span className="min-w-0 font-medium">{x.region_name}</span><span className="font-semibold">{inr(x.total_cost)}</span></p>
                <p className="text-muted">{x.material_name}</p>
                <p className="text-sm text-muted">{num(x.measure)} {x.measure_unit}, buy {num(x.quantity.final)} {x.quantity.unit}</p>
              </li>
            ))}
          </ul>
          <h3 className="mt-5 mb-1.5 text-base leading-snug tracking-normal">Cost by kind</h3>
          <ul className="nums divide-y divide-line border-y border-line">
            {estimate.categories.map((c) => <li key={c.category} className="py-2.5"><p className="flex justify-between"><span>{c.category}</span><span className="font-semibold">{inr(c.total_cost)}</span></p><p className="text-sm text-muted">{inr(c.material_cost)} material, {inr(c.labour_cost)} labour</p></li>)}
          </ul>
        </details>
      )}
      {estimate?.warnings.map((w) => <Notice key={w}>{w}</Notice>)}
      <div className="text-[15px]">
        <h3 className="mb-1.5 text-base leading-snug tracking-normal">Ask the contractor to</h3>
        <ul className="space-y-1">
          <li>Measure the walls on site.</li>
          <li>Replace the sample rates.</li>
          <li>Price scaffolding, wall repair, demolition, transport and taxes.</li>
        </ul>
      </div>
      <Field label="Notes for the report">
        {(id) => (
          <textarea
            id={id} rows={3} maxLength={2000} defaultValue={project.notes} placeholder="Working hours, access, damp spots" className="field h-auto py-2.5"
            onBlur={(e) => { const notes = e.target.value.trim(); if (notes !== project.notes) act(() => api.updateProject(project.id, { notes })) }}
          />
        )}
      </Field>
    </Workspace>
  )
}
