/** The layout of every project step: the photo stays put on the left, the panel says what to do with it. */
export default function Workspace({ ratio, stage, tools, children, action, back }) {
  return (
    <main className="workspace" style={{ '--ratio': ratio }}>
      <div className="relative flex min-h-0 min-w-0 flex-col">
        <section aria-label="House photo" className="stage lg:flex-1">{stage}</section>
        {tools}
      </div>
      <aside className="flex min-h-0 flex-col bg-white">
        <div className="flex-1 space-y-5 px-4 pt-5 pb-6 sm:px-6 lg:min-h-0 lg:overflow-y-auto lg:pt-6.5">{children}</div>
        <div className="flex flex-col gap-1 border-line bg-white px-4 pt-3 pb-3 max-lg:sticky max-lg:bottom-0 max-lg:z-20 max-lg:border-t sm:px-6 lg:pb-4">{action}{back}</div>
      </aside>
    </main>
  )
}
