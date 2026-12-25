import { ArrowUp } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { useApp } from '../../App.jsx'
import { Button } from '../../components/ui.jsx'
import { exact, inr } from '../../services/format.js'

const FIRST = ['Modern look under ₹80,000', 'Warm wood around the door', 'Low cost, no tiles']
const NEXT = ['Make it cheaper', 'Darker pillar', 'Keep the railing as it is']

/** One line where people say what they want. Follow-ups change the suggestion that is open. */
export function AskBar({ onAsk, thinking, refusal, open, onType, className = '' }) {
  const [text, setText] = useState('')
  const [near, setNear] = useState(false)
  const input = useRef(null)
  const send = (message) => {
    if (message.trim().length < 2 || thinking) return
    setText('')
    input.current?.blur()
    onAsk(message.trim())
  }
  return (
    <div className={`relative ${className}`} onFocus={() => setNear(true)} onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && setNear(false)}>
      {refusal && !thinking && <p role="alert" className="appear rounded-xl bg-white p-4 text-[15px] lg:absolute lg:inset-x-0 lg:bottom-full lg:mb-2">{refusal}</p>}
      {near && !text && !refusal && !thinking && (
        <div className="appear flex flex-wrap gap-2 max-lg:pb-2 lg:absolute lg:inset-x-0 lg:bottom-full lg:justify-center lg:pb-2">
          {(open ? NEXT : FIRST).map((t) => <button key={t} type="button" onMouseDown={(e) => e.preventDefault()} onClick={() => send(t)} className="h-10 rounded-[10px] bg-white px-3.5 text-[15px] transition-colors hover:bg-wash max-lg:border max-lg:border-line">{t}</button>)}
        </div>
      )}
      <form onSubmit={(e) => { e.preventDefault(); send(text) }} className="flex h-13 items-center rounded-xl bg-white pr-1 pl-4 transition-shadow has-[input:focus-visible]:ring-2 has-[input:focus-visible]:ring-ink max-lg:border max-lg:border-edge">
        <input
          ref={input} value={text} maxLength={300} enterKeyHint="send" autoComplete="off" disabled={thinking}
          aria-label={open ? 'Change this suggestion' : 'Describe a look or a budget'} placeholder={thinking ? 'Working out your design' : open ? 'Change something about it' : 'Describe a look or a budget'}
          onChange={(e) => { setText(e.target.value); onType?.() }}
          className="h-full min-w-0 flex-1 bg-transparent outline-none placeholder:text-[#6a6a6a]"
        />
        <button type="submit" aria-label="Send" disabled={text.trim().length < 2 || thinking} className="flex size-11 shrink-0 items-center justify-center rounded-lg bg-ink text-white transition-colors duration-150 disabled:bg-transparent disabled:text-[#8d8d8d]">
          <ArrowUp size={20} aria-hidden />
        </button>
      </form>
    </div>
  )
}

/** Six ready looks, for a design that has no materials yet. */
export function Looks({ onAsk, thinking }) {
  const { caps } = useApp()
  return (
    <>
      <div>
        <h2>Start with a look</h2>
        <p className="mt-2 text-muted">Each one picks a material for every part and adds up the cost. You can change anything after.</p>
      </div>
      <ul className="-mx-2 max-lg:grid max-lg:grid-cols-2">
        {caps.looks.map((look) => (
          <li key={look.key}>
            <button type="button" disabled={thinking} onClick={() => onAsk(look.title)} className="flex w-full items-center gap-3.5 rounded-[10px] p-2 text-left transition-colors duration-150 hover:bg-wash disabled:text-muted">
              <span aria-hidden className="flex h-11 w-16 shrink-0 overflow-hidden rounded-lg border border-ink/10">
                {look.colors.map((c, i) => <i key={c + i} className={i ? 'w-1/4' : 'w-1/2'} style={{ background: c }} />)}
              </span>
              {look.title}
            </button>
          </li>
        ))}
      </ul>
      <p className="text-muted">Or click a part of the photo and pick its material yourself.</p>
    </>
  )
}

const listed = (names) => (names.length < 2 ? names[0] : `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`)

/** What the assistant chose, what it costs and why. Every number comes from the same calculator as the estimate. */
export function Answer({ answer, name, onAsk, thinking, onPart }) {
  const { caps } = useApp()
  const closest = caps.looks.find((l) => l.key === answer.brief.look)?.title
  const heading = useRef(null)
  useEffect(() => { heading.current?.focus({ preventScroll: true }) }, [answer])
  const changed = answer.choices.filter((c) => c.kind === 'look' || c.kind === 'wish')
  const same = answer.choices.filter((c) => c.kind === 'kept' && c.material_id).map((c) => c.part.toLowerCase())
  const bare = answer.choices.filter((c) => !c.material_id).map((c) => c.part.toLowerCase())
  const { how, budget, total, upgrade } = answer
  const ms = Object.values(how.ms).reduce((a, b) => a + b, 0)

  return (
    <div className="space-y-5">
      <div>
        <h2 ref={heading} tabIndex={-1} className="break-words outline-none">{name}</h2>
        <p className="price nums mt-3 text-[2.75rem]">{inr(total)}</p>
        <p className="nums mt-2 text-muted">{budget ? `${inr(budget - total)} under your limit of ${inr(budget)}.` : 'Material and labour, at sample rates.'}</p>
      </div>
      <ul className="divide-y divide-line border-y border-line">
        {changed.map((c) => (
          <li key={c.part + c.material_id}>
            <button type="button" onClick={() => onPart(c.region_ids[0])} className="group flex w-full gap-3 py-3 text-left">
              <i aria-hidden className="mt-0.5 size-9 shrink-0 rounded-lg border border-ink/15" style={{ background: c.color }} />
              <span className="min-w-0 flex-1">
                <span className="flex items-baseline justify-between gap-3"><span className="font-medium group-hover:underline">{c.part}</span><span className="nums">{inr(c.cost)}</span></span>
                <span className="block text-[15px]">{c.material}</span>
                {c.reason && <span className="mt-0.5 block text-sm text-muted">{c.reason}</span>}
              </span>
            </button>
          </li>
        ))}
      </ul>
      {answer.savings.slice(0, 2).map((s) => (
        <p key={s.part} className="text-[15px]">To stay under the limit, the {s.part.toLowerCase()} {s.used === 'As it is' ? 'stays as it is' : `gets ${s.used.toLowerCase()}`} instead of {s.instead_of.toLowerCase()}. That saves <span className="nums">{inr(s.saves)}</span>.</p>
      ))}
      {upgrade && (
        <div className="rounded-[10px] bg-wash p-4 text-[15px]">
          <p><span className="nums font-medium">{inr(upgrade.extra)}</span> more gets {upgrade.material.toLowerCase()} on the {upgrade.part.toLowerCase()}.</p>
          <button type="button" disabled={thinking} onClick={() => onAsk(`under ₹${upgrade.budget}`)} className="underlined mt-1 h-9 font-medium">Raise the limit to {inr(upgrade.budget)}</button>
        </div>
      )}
      {answer.notes.map((n) => <p key={n} className="text-[15px] text-muted">{n}</p>)}
      {(same.length > 0 || bare.length > 0) && <p className="text-[15px] text-muted">{[same.length && `Kept from before: ${listed(same)}.`, bare.length && `Left as it is: ${listed(bare)}.`].filter(Boolean).join(' ')}</p>}
      <details className="group border-t border-line pt-1 text-[15px]">
        <summary className="underlined flex h-11 items-center text-muted hover:text-ink">How this was worked out</summary>
        <dl className="space-y-3 pb-2">
          <div><dt className="font-medium">Understood</dt><dd className="text-muted">{answer.understood.join('. ')}.</dd></div>
          <div>
            <dt className="font-medium">Reading</dt>
            <dd className="text-muted">
              {how.reader === 'claude' ? `Your words were read by ${how.model}.`
                : how.how === 'meaning' ? `No style was named, so a language model on this server compared your words with six looks. Closest: ${closest}, similarity ${how.similarity.toFixed(2)} out of 1.`
                  : 'Read on this server. Your words were not sent anywhere.'}
            </dd>
          </div>
          <div><dt className="font-medium">Choosing</dt><dd className="nums text-muted">{how.options} priced options make {how.combinations.toLocaleString('en-IN')} combinations. A search covers all of them and returns the best one{budget ? ' inside the limit' : ''}.</dd></div>
          <div><dt className="font-medium">Cost</dt><dd className="nums text-muted">{exact(total)}, from the same calculator as the Cost step. No AI in the arithmetic. {ms < 1000 ? `All of it took ${Math.round(ms)} ms.` : ''}</dd></div>
        </dl>
      </details>
    </div>
  )
}

export function AnswerActions({ onKeep, onUndo, busy }) {
  return (
    <>
      <Button variant="primary" busy={busy} onClick={onKeep}>Keep this design</Button>
      <Button variant="quiet" disabled={Boolean(busy)} onClick={onUndo}>Undo</Button>
    </>
  )
}
