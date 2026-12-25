import { AlertTriangle, CheckCircle2, Info, LoaderCircle, X } from 'lucide-react'
import { createContext, useCallback, useContext, useEffect, useId, useMemo, useRef, useState } from 'react'

const BUTTON = {
  primary: 'bg-brand text-white hover:bg-brand-dark disabled:bg-[#8f8f8f]',
  secondary: 'border border-edge bg-white text-ink hover:border-brand hover:bg-brand-soft disabled:text-[#8a8a8a] disabled:bg-white disabled:border-line',
  ghost: 'text-ink hover:bg-brand-soft disabled:text-[#8a8a8a]',
  danger: 'text-bad hover:bg-bad-soft',
  // On the dark dock
  dock: 'bg-white/10 text-white hover:bg-white/20',
  light: 'bg-white text-ink hover:bg-sun disabled:bg-white/20 disabled:text-white/70',
}

export function Button({ variant = 'secondary', size = 'md', busy, icon: Icon, className = '', children, disabled, ...rest }) {
  const dims = size === 'sm' ? 'h-9 px-3 text-sm' : 'h-11 px-5'
  return (
    <button
      type="button"
      disabled={disabled || busy}
      className={`inline-flex shrink-0 items-center justify-center gap-2 rounded-lg font-semibold whitespace-nowrap transition-colors ${dims} ${BUTTON[variant]} ${className}`}
      {...rest}
    >
      {busy ? <LoaderCircle size={17} className="animate-spin" aria-hidden /> : Icon && <Icon size={17} aria-hidden />}
      {children}
    </button>
  )
}

export function IconButton({ icon: Icon, label, active, className = '', ...rest }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      className={`inline-flex size-9 shrink-0 items-center justify-center rounded-lg transition-colors disabled:opacity-40 ${active ? 'bg-brand text-white' : 'text-ink hover:bg-brand-soft'} ${className}`}
      {...rest}
    >
      <Icon size={18} aria-hidden />
    </button>
  )
}

const NOTICE = {
  info: { icon: Info, box: 'bg-brand-soft', tone: 'text-brand' },
  warn: { icon: AlertTriangle, box: 'bg-sun-soft', tone: 'text-[#7a5a00]' },
  bad: { icon: AlertTriangle, box: 'bg-bad-soft', tone: 'text-bad' },
  good: { icon: CheckCircle2, box: 'bg-good-soft', tone: 'text-good' },
}

export function Notice({ kind = 'info', children, action, className = '' }) {
  const { icon: Icon, box, tone } = NOTICE[kind]
  return (
    <div role={kind === 'bad' ? 'alert' : undefined} className={`flex items-start gap-2.5 rounded-lg px-3.5 py-2.5 text-sm ${box} ${className}`}>
      <Icon size={17} className={`mt-0.5 shrink-0 ${tone}`} aria-hidden />
      <div className="min-w-0 flex-1">{children}</div>
      {action}
    </div>
  )
}

export function Loading({ children = 'Loading' }) {
  return (
    <div role="status" className="flex items-center justify-center gap-3 py-24 text-muted">
      <LoaderCircle className="animate-spin" aria-hidden /> {children}
    </div>
  )
}

export function Badge({ children, tone = 'plain' }) {
  const tones = {
    plain: 'bg-plaster text-muted',
    good: 'bg-good-soft text-good',
    warn: 'bg-sun-soft text-[#6b5000]',
  }
  return <span className={`inline-block rounded px-1.5 py-0.5 text-xs font-medium whitespace-nowrap ${tones[tone]}`}>{children}</span>
}

export function Modal({ title, onClose, children, width = 'max-w-md' }) {
  const ref = useRef(null)
  const titleId = useId()
  useEffect(() => {
    const dialog = ref.current
    dialog.showModal()
    return () => dialog.close()
  }, [])
  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(e) => { e.preventDefault(); onClose() }}
      onMouseDown={(e) => e.target === ref.current && onClose()}
      className={`m-auto w-[calc(100%-2rem)] ${width} rounded-2xl p-0 text-ink shadow-2xl backdrop:bg-ink/70`}
    >
      <div className="p-6 sm:p-8">
        <div className="mb-4 flex items-start justify-between gap-4">
          <h2 id={titleId} className="text-2xl">{title}</h2>
          <IconButton icon={X} label="Close" onClick={onClose} className="-mt-1.5 -mr-2" />
        </div>
        {children}
      </div>
    </dialog>
  )
}

export function Field({ label, hint, children }) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-sm text-muted">{hint}</span>}
    </label>
  )
}

/** Number box that saves on Enter or when focus leaves, and only when the value changed. */
export function NumberCell({ value, onCommit, label, min = 0, step = 'any', placeholder, className = 'w-24', disabled }) {
  const [draft, setDraft] = useState(null)
  const cancelled = useRef(false)
  const shown = draft ?? (value ?? '')
  const commit = (e) => {
    // Text the browser cannot read as a number reaches us as '', which must not count as clearing the cell
    if (draft === null || cancelled.current || e.target.validity.badInput) { cancelled.current = false; setDraft(null); return }
    const next = draft === '' ? null : Number(draft)
    setDraft(null)
    if (next !== (value ?? null) && (next === null || Number.isFinite(next))) onCommit(next)
  }
  return (
    <input
      type="number" inputMode="decimal" aria-label={label} title={label} min={min} step={step} disabled={disabled}
      placeholder={placeholder}
      value={shown}
      onFocus={(e) => e.target.select()}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === 'Enter') e.currentTarget.blur()
        if (e.key === 'Escape') { cancelled.current = true; e.currentTarget.blur() }
      }}
      className={`field text-right ${className}`}
    />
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
    setToasts((t) => [...t.slice(-2), { id, kind, text, action }])
    setTimeout(() => remove(id), kind === 'bad' || action ? 8000 : 4000)
  }, [remove])
  const value = useMemo(() => ({
    good: (text, action) => push('good', text, action),
    bad: (error) => push('bad', error?.message ?? String(error)),
  }), [push])
  return (
    <ToastContext value={value}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed inset-x-0 bottom-24 z-50 flex flex-col items-center gap-2 px-4 lg:right-auto lg:bottom-5 lg:left-0 lg:w-104 lg:pl-5">
        {toasts.map((t) => (
          <div key={t.id} className="pointer-events-auto w-full max-w-md shadow-lg">
            <Notice kind={t.kind} action={(
              <span className="-my-1.5 flex items-center">
                {t.action && <Button size="sm" variant="ghost" onClick={() => { t.action.run(); remove(t.id) }}>{t.action.label}</Button>}
                <IconButton icon={X} label="Dismiss" onClick={() => remove(t.id)} />
              </span>
            )}
            >
              {t.text}
            </Notice>
          </div>
        ))}
      </div>
    </ToastContext>
  )
}
