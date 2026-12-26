import { StageTag } from './PhotoStage.jsx'

/** The chosen photo fills the stage at once, while it is still on its way to the server. */
export default function UploadCover({ upload }) {
  return (
    <div className="flex min-h-dvh flex-col lg:h-dvh">
      <div className="flex h-15 shrink-0 items-center border-b border-line px-4 sm:px-6"><img src="/favicon.svg" alt="" className="size-7.5" /></div>
      <main className="workspace">
        <section aria-label="Your photo" className="stage"><img src={upload.picked?.url} alt="The photo you chose" className="absolute inset-0 size-full object-contain" /><StageTag>{upload.busy}</StageTag></section>
        <aside className="space-y-4 p-6">
          <h2>Your photo is on its way</h2>
          <p className="text-muted">It is checked for light, focus and size. Location data is removed.</p>
          <div className="h-1 overflow-hidden rounded-full bg-line"><i className="block h-full origin-left bg-ink transition-transform duration-300" style={{ transform: `scaleX(${upload.progress ?? 1})` }} /></div>
        </aside>
      </main>
    </div>
  )
}
