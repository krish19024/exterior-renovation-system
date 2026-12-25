const SOURCES = [
  ['AI-generated', 'Suggested outlines and the optional AI picture. Each outline shows a confidence value and needs your confirmation.'],
  ['Corrected by you', 'Any outline you move, relabel or draw, and any size you type. These always win over AI and photo estimates.'],
  ['Calculated', 'Areas, quantities and costs. Plain arithmetic from the sizes and rates on screen. No AI is involved.'],
  ['Assumed', 'Standard door height, pillar depth and similar defaults. Always labelled, and replaced when you enter a real value.'],
]
const FORMULAS = [
  ['Photo scale', 'real length / length in pixels', '7 ft door / 280 px = 0.025 ft per px'],
  ['Net wall area', 'gross area - windows - doors - overlapping sections', '200 - 20 - 21 = 159 sq ft'],
  ['Pillar area', 'exposed perimeter x height', '2 x (1.5 + 1.5) x 10 = 60 sq ft'],
  ['Paint', 'area x coats / coverage, plus wastage', '200 x 2 / 100 + 10% = 4.4 litres'],
  ['Tiles', 'area / tile area, plus wastage, rounded up', '100 / 4 + 10% = 28 tiles'],
  ['Cladding and panels', 'area, plus wastage', '150 + 10% = 165 sq ft'],
  ['Material cost', 'required quantity x material rate', '11 litres x ₹350 = ₹3,850'],
  ['Labour cost', 'net area or railing length x labour rate', '500 sq ft x ₹20 = ₹10,000'],
]
const LIMITS = [
  ['One photo is flat', 'It cannot show depth, hidden sides or the back of the house. Only visible faces are counted.'],
  ['Angles distort size', 'Walls further away or turned from the camera look smaller. Use the four corner scale for angled photos, or type real sizes.'],
  ['AI misses things', 'Parapets, gates and railings need to be marked by hand. Trees and vehicles in front of a wall can confuse the outline.'],
  ['The picture is a concept', 'Real shades, joints and textures will differ. Always ask for a physical sample.'],
  ['Rates are samples', 'They are for demonstration. Scaffolding, repairs, transport and taxes are not included.'],
  ['No structural check', 'Heavy stone, new railings and upper-floor cladding need a qualified professional.'],
]

const Section = ({ title, children }) => <section className="grid gap-6 border-t border-line py-12 lg:grid-cols-[4fr_8fr] lg:gap-10"><h2 className="text-3xl sm:text-4xl">{title}</h2><div className="min-w-0">{children}</div></section>

export default function HowItWorks() {
  return (
    <main className="wrap pt-10 pb-12 sm:pt-14">
      <h1 className="display rise mx-auto max-w-[11ch] text-center">How the numbers are made</h1>
      <p className="mx-auto mt-6 mb-16 max-w-[46ch] text-center text-balance text-lg text-muted">Every figure can be traced back to a size, a rate or a stated assumption.</p>
      <Section title="Where each result comes from">
        <dl className="panel divide-y divide-line">{SOURCES.map(([t, d]) => <div key={t} className="grid gap-1 px-5 py-4 sm:grid-cols-[180px_1fr]"><dt className="font-semibold">{t}</dt><dd className="text-muted">{d}</dd></div>)}</dl>
      </Section>
      <Section title="Formulas">
        <div className="panel relative overflow-x-auto"><table className="w-full min-w-[640px]"><thead><tr className="border-b border-line text-left text-sm text-muted"><th scope="col" className="px-5 py-2.5">Result</th><th scope="col" className="px-3 py-2.5">Formula</th><th scope="col" className="px-5 py-2.5">Example</th></tr></thead><tbody className="divide-y divide-line">{FORMULAS.map(([a, b, c]) => <tr key={a}><th scope="row" className="px-5 py-3 text-left font-semibold">{a}</th><td className="px-3 py-3">{b}</td><td className="px-5 py-3 text-muted">{c}</td></tr>)}</tbody></table></div>
      </Section>
      <Section title="Limits to keep in mind">
        <dl className="grid gap-x-10 gap-y-6 sm:grid-cols-2">{LIMITS.map(([t, d]) => <div key={t}><dt className="font-semibold">{t}</dt><dd className="mt-1 text-muted">{d}</dd></div>)}</dl>
      </Section>
    </main>
  )
}
