import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { useApp } from '../App.jsx'
import SiteHeader from '../components/SiteHeader.jsx'
import { api } from '../services/api.js'

const SUM = [
  ['You mark', 'A 7 ft door', 'sets the scale of the photo'],
  ['The app measures', '80.47 sq ft', 'three sides of the pillar'],
  ['It adds wastage', '88.52 sq ft', '80.47 plus 10%'],
  ['Material', '₹15,933.60', '88.52 × ₹180'],
  ['Labour', '₹4,023.50', '80.47 × ₹50'],
]
const MODELS = [
  ['Finds windows and doors', 'OWL-ViT', 'Apache 2.0'],
  ['Turns a click into an outline', 'SlimSAM', 'Apache 2.0'],
  ['Separates house, sky and trees', 'SegFormer B0', 'research use'],
  ['Depth for the 3D view', 'Depth Anything V2 Small', 'Apache 2.0'],
  ['Matches your words to a style', 'MiniLM L6', 'Apache 2.0'],
]
const FORMULAS = [
  ['Photo scale', 'real length / length in pixels', '7 ft door / 280 px = 0.025 ft per px'],
  ['Net wall area', 'whole area, less windows, doors and overlapping parts', '200 - 20 - 21 = 159 sq ft'],
  ['Pillar area', 'sides you can see x height', '2 x (1.5 + 1.5) x 10 = 60 sq ft'],
  ['Paint', 'area x coats / coverage, plus wastage', '200 x 2 / 100 + 10% = 4.4 litres'],
  ['Tiles', 'area / tile area, plus wastage, rounded up', '100 / 4 + 10% = 28 tiles'],
  ['Cladding and panels', 'area, plus wastage', '150 + 10% = 165 sq ft'],
  ['Material cost', 'quantity x material rate', '11 litres x ₹350 = ₹3,850'],
  ['Labour cost', 'area or railing length x labour rate', '500 sq ft x ₹20 = ₹10,000'],
]
const LIMITS = [
  ['A photo is flat', 'Hidden sides and the back of the house are not counted.'],
  ['Angles change sizes', 'Walls far from the camera look smaller. Mark a rectangle on photos taken at an angle, or type real sizes.'],
  ['AI misses things', 'Check every outline. Mark railings, upper walls and gates yourself.'],
  ['The picture is a concept', 'Real shades, joints and textures differ. Ask for a sample.'],
  ['Rates are samples', 'Scaffolding, repairs, transport and taxes are not included.'],
  ['Not a safety check', 'Heavy stone, railings and work on upper floors need a professional.'],
]

const Row = ({ label, value, note, last }) => (
  <div className={`grid items-baseline gap-x-6 py-3.5 sm:grid-cols-[10rem_12.5rem_1fr] sm:py-4 ${last ? 'border-t-2 border-ink' : 'border-t border-line'}`}>
    <dt className={last ? 'font-semibold' : 'text-muted'}>{label}</dt>
    <dd className={`nums font-semibold tracking-[-0.03em] ${last ? 'text-[2rem] leading-tight' : 'text-2xl'}`}>{last ? <span className="-mx-2 rounded-lg bg-sun px-2 py-1">{value}</span> : value}</dd>
    <dd>{note}</dd>
  </div>
)

/** One square per case: filled when the app got it right. */
function Tally({ right, of, small }) {
  return (
    <span aria-hidden className={`flex flex-wrap ${small ? 'gap-[2px]' : 'gap-1'}`}>
      {Array.from({ length: of }, (_, i) => <i key={i} className={`${small ? 'size-[5px] rounded-[1px]' : 'size-3 rounded-[3px]'} ${i < right ? 'bg-ink' : 'border border-edge'}`} />)}
    </span>
  )
}

function Result({ title, right, of, small, children }) {
  return (
    <div className="grid gap-x-10 gap-y-3 border-t border-line py-6 xl:grid-cols-[1fr_1fr]">
      <div>
        <h3 className="text-base leading-snug tracking-normal">{title}</h3>
        <p className="nums mt-1 text-[2.5rem] leading-tight font-semibold tracking-[-0.045em]">{right} of {of}</p>
        <p className="mt-1 max-w-[46ch] text-muted">{children}</p>
      </div>
      <div className="xl:pt-2"><Tally right={right} of={of} small={small} /></div>
    </div>
  )
}

function Results() {
  const [data, setData] = useState(null)
  useEffect(() => { api.evaluation().then(setData).catch(() => setData(false)) }, [])
  if (data === false) return null
  if (!data) return <div className="skeleton h-96" />
  const { reader, search, sections } = data
  const { detection: d, one_click: click, seconds } = sections
  const asked = reader.unseen.reduce((n, s) => n + s.requests, 0)
  const count = (key) => reader.unseen.reduce((n, s) => n + s[key], 0)
  return (
    <section>
      <h2 className="text-[2rem] tracking-[-0.04em]">How often the AI is right</h2>
      <p className="mt-2 max-w-[62ch] text-muted">Each square is one test case, filled when the app got it right. The answers were written by hand first. The tests are small, so read them as a guide, not a guarantee.</p>
      <div className="mt-6">
        <Result title="Windows and doors found without help" right={d.found} of={d.marked}>
          On {sections.photos} photos of Indian houses. {d.suggested - d.found} of its {d.suggested} suggestions were wrong. The model used before found {d.before.found} with {d.before.suggested} suggestions, so it was replaced. The new one was picked on these photos: expect a little less on yours.
        </Result>
        <Result title="Windows and doors outlined by one click" right={click.openings.good} of={click.openings.outlines}>
          At least 70% overlap with the outline drawn by hand, in {seconds.click} seconds. Large walls need more clicks.
        </Result>
        <Result title="Requests understood in full, first try" right={count('all_right')} of={asked}>
          New sentences the app had never seen, such as “warm wood under 90 thousand, no tiles”. The budget alone was right in {count('budget')} of {asked}.
        </Result>
        <Result title="Suggested designs inside the budget" right={search.checks - search.over_budget} of={search.checks} small>
          {search.same_as_brute_force === search.checks ? 'Each was also the best possible one, checked by trying every combination.' : `${search.same_as_brute_force} were also the best possible ones.`} The search is exact, so this one is a guarantee.
        </Result>
      </div>
    </section>
  )
}

export default function HowItWorks() {
  const { caps } = useApp()
  return (
    <div className="min-h-dvh">
      <SiteHeader />
      <main className="grid lg:grid-cols-[30rem_minmax(0,1fr)]">
        <div className="relative lg:sticky lg:top-0 lg:h-dvh">
          <img src="/pillar.jpg" alt="The corner pillar of the sample house with sandstone cladding" className="h-72 w-full object-cover object-[50%_30%] lg:h-full" />
          <span className="tag absolute top-3 left-3 lg:top-6 lg:left-6">Corner pillar, sandstone</span>
        </div>
        <div className="space-y-20 px-4 pt-7 pb-16 sm:px-6 lg:px-14">
          <section>
            <h1 className="text-[2.25rem] tracking-[-0.045em] sm:text-[3.25rem]">Where ₹19,957.10 comes from</h1>
            <p className="mt-3 text-muted">Follow one real part of one house. Every figure in the app is made the same way.</p>
            <dl className="mt-6">
              {SUM.map(([label, value, note]) => <Row key={label} label={label} value={value} note={note} />)}
              <Row last label="Total" value="₹19,957.10" note="no AI in the arithmetic" />
            </dl>
          </section>

          <Results />

          <section>
            <h2 className="text-[2rem] tracking-[-0.04em]">Where the AI runs</h2>
            <p className="mt-2 max-w-[62ch] text-muted">On this server, on an ordinary processor. Your photo is not sent to another company{caps.assistant === 'local' ? ', and neither are your words' : `. Your words are read by ${caps.assistant}`}.</p>
            <ul className="mt-5">
              {MODELS.map(([job, model, licence]) => <li key={model} className="grid gap-x-6 border-t border-line py-3 sm:grid-cols-[1fr_1fr_7rem]"><span>{job}</span><span className="font-semibold">{model}</span><span className="text-muted sm:text-right">{licence}</span></li>)}
            </ul>
          </section>

          <section>
            <h2 className="text-[2rem] tracking-[-0.04em]">What it cannot do</h2>
            <dl className="mt-5 grid gap-x-10 gap-y-6 sm:grid-cols-2 xl:grid-cols-3">
              {LIMITS.map(([t, text]) => <div key={t}><dt className="font-semibold">{t}</dt><dd className="mt-0.5 text-muted">{text}</dd></div>)}
            </dl>
          </section>

          <section>
            <h2 className="text-[2rem] tracking-[-0.04em]">All 8 formulas</h2>
            <ul className="nums mt-5">
              {FORMULAS.map(([name, formula, example]) => <li key={name} className="grid gap-x-6 border-t border-line py-3 xl:grid-cols-[11rem_1fr_1fr]"><span className="font-semibold">{name}</span><span>{formula}</span><span className="text-muted">{example}</span></li>)}
            </ul>
          </section>
          <p><Link to="/home" className="underlined">See the first page again</Link></p>
        </div>
      </main>
    </div>
  )
}
