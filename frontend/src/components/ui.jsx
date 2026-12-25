import { X } from 'lucide-react'
import { createContext, useCallback, useContext, useEffect, useId, useMemo, useRef, useState } from 'react'

const BUTTON = {
  // One bright button per screen: the next step
  primary: 'h-13 rounded-[10px] bg-sun px-5.5 font-semibold hover:bg-sun-deep disabled:bg-[#efeee9] disabled:text-[#6f6f6f]',
  secondary: 'h-11 rounded-[10px] border border-edge bg-white px-4 text-[15px] font-medium hover:border-ink hover:bg-wash disabled:border-line disabled:text-[#767676]',
  quiet: 'h-11 rounded-[10px] px-3 text-[15px] text-muted hover:text-ink hover:underline underline-offset-3 disabled:text-[#767676]',
  danger: 'h-11 rounded-[10px] px-3 text-[15px] font-medium text-bad hover:bg-bad-soft',
  onPhoto: 'h-11 rounded-[10px] bg-white px-4 text-[15px] font-medium hover:bg-wash aria-pressed:bg-ink aria-pressed:text-white',
}
export const buttonClass = (variant = 'secondary') => `inline-flex shrink-0 items-center justify-center gap-2.5 whitespace-nowrap transition-colors duration-150 active:translate-y-px ${BUTTON[variant]}`

export function Button({ variant = 'secondary', busy, icon: Icon, className = '', children, disabled, ...rest }) {
  return (
    <button type="button" disabled={disabled || Boolean(busy)} aria-busy={busy ? true : undefined} className={`${buttonClass(variant)} ${className}`} {...rest}>
      {Icon && !busy && <Icon size={19} strokeWidth={1.8} aria-hidden />}
      {busy || children}
    </button>
  )
}

export function IconButton({ icon: Icon, label, className = '', ...rest }) {
  return (
    <button
      type="button" aria-label={label} title={label}
      className={`inline-flex size-11 shrink-0 items-center justify-center rounded-[10px] transition-colors duration-150 hover:bg-wash disabled:text-[#a5a5a5] disabled:hover:bg-transparent ${className}`}
      {...rest}
    >
      <Icon size={20} strokeWidth={1.8} aria-hidden />
    </button>
  )
}

/** Pick one of a few. */
export function Choice({ label, options, value, onChange, className = '' }) {
  return (
    <div role="radiogroup" aria-label={label} className={`flex rounded-[10px] border border-[#d9d9d6] bg-white p-[3px] ${className}`}>
      {options.map((o) => (
        <button
          key={o.value} type="button" role="radio" aria-checked={o.value === value} onClick={() => onChange(o.value)}
          className="h-9.5 min-w-0 flex-1 truncate rounded-[7px] px-3 text-[15px] font-medium transition-colors duration-150 hover:bg-wash aria-checked:bg-ink aria-checked:text-white"
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function Notice({ kind = 'info', children, className = '' }) {
  const look = kind === 'bad' ? 'bg-bad-soft text-bad' : 'bg-wash'
  return <div role={kind === 'bad' ? 'alert' : 'status'} className={`rounded-[10px] px-4 py-3 text-[15px] ${look} ${className}`}>{children}</div>
}

export function Field({ label, hint, aside, children }) {
  const id = useId()
  return (
    <div>
      <div className="mb-1.5 flex items-baseline justify-between text-sm">
        <label htmlFor={id} className="font-medium">{label}</label>
        {aside}
      </div>
      {children(id)}
      {hint && <p className="mt-1.5 text-sm text-muted">{hint}</p>}
    </div>
  )
}

export function Modal({ title, onClose, children, wide }) {
  const ref = useRef(null)
  const titleId = useId()
  useEffect(() => {
    const dialog = ref.current
    dialog.showModal()
    return () => dialog.close()
  }, [])
  return (
    <dialog
      ref={ref} aria-labelledby={titleId}
      onCancel={(e) => { e.preventDefault(); onClose() }}
      onMouseDown={(e) => e.target === ref.current && onClose()}
      className={`m-auto max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] ${wide ? 'max-w-3xl' : 'max-w-md'} appear overflow-y-auto rounded-[18px] p-0 text-ink backdrop:bg-ink/60`}
    >
      <div className="p-6 sm:p-7">
        <div className="mb-5 flex items-start justify-between gap-4">
          <h2 id={titleId}>{title}</h2>
          <IconButton icon={X} label="Close" onClick={onClose} className="-mt-2 -mr-2.5" />
        </div>
        {children}
      </div>
    </dialog>
  )
}

/** Number box that saves on Enter or when focus leaves, and only when the value changed. */
export function NumberField({ value, onCommit, label, className = '', ...rest }) {
  const [draft, setDraft] = useState(null)
  const cancelled = useRef(false)
  const commit = (e) => {
    // Text the browser cannot read as a number reaches us as '', which must not count as clearing the box
    if (draft === null || cancelled.current || e.target.validity.badInput) { cancelled.current = false; setDraft(null); return }
    const next = draft === '' ? null : Number(draft)
    setDraft(null)
    if (next !== (value ?? null) && (next === null || Number.isFinite(next))) onCommit(next)
  }
  return (
    <label className="block min-w-0 text-sm">
      <span className="mb-1.5 block truncate font-medium">{label}</span>
      <input
        type="number" inputMode="decimal" min={0} step="any" value={draft ?? value ?? ''}
        onFocus={(e) => e.target.select()} onChange={(e) => setDraft(e.target.value)} onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === 'Enter') e.currentTarget.blur()
          if (e.key === 'Escape') { cancelled.current = true; e.currentTarget.blur() }
        }}
        className={`field nums text-base ${className}`} {...rest}
      />
    </label>
  )
}

const ToastContext = createContext(null)
let toastId = 0
export const useToast = () => useContext(ToastContext)

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const remove = useCallback((id) => setToasts((t) => t.filter((x) => x.id !== id)), [])
  const push = useCallback((kind, text, action) => {
    const id = ++toastId // not crypto.randomUUID: browsers only offer that on https and localhost
    setToasts((t) => [...t.slice(-1), { id, kind, text, action }])
    setTimeout(() => remove(id), kind === 'bad' || action ? 8000 : 4000)
  }, [remove])
  const value = useMemo(() => ({
    say: (text, action) => push('info', text, action),
    bad: (error) => push('bad', error?.message ?? String(error)),
  }), [push])
  return (
    <ToastContext value={value}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed inset-x-0 top-[72px] z-50 flex flex-col items-center gap-2 px-4">
        {toasts.map((t) => (
          <div key={t.id} role={t.kind === 'bad' ? 'alert' : undefined} className={`appear pointer-events-auto flex max-w-lg items-center gap-1 rounded-[10px] py-1 pr-1 pl-4 text-[15px] text-white ${t.kind === 'bad' ? 'bg-bad' : 'bg-ink'}`}>
            <span className="py-2">{t.text}</span>
            {t.action && <button type="button" onClick={() => { t.action.run(); remove(t.id) }} className="h-10 rounded-lg px-3 font-semibold text-sun hover:bg-white/10">{t.action.label}</button>}
            <IconButton icon={X} label="Dismiss" onClick={() => remove(t.id)} className="hover:bg-white/15 focus-visible:outline-white" />
          </div>
        ))}
      </div>
    </ToastContext>
  )
}
