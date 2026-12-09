import { cloneElement, createContext, isValidElement, useCallback, useContext, useId, useState } from 'react'

export function Spinner() {
  return <div className="spinner" role="status" aria-label="Loading" />
}

export function Empty({ title, children }) {
  return (
    <div className="empty">
      <img src="/beav.png" alt="" />
      <h3>{title}</h3>
      {children && <div>{children}</div>}
    </div>
  )
}

export function ErrorBox({ error }) {
  if (!error) return null
  return (
    <div className="error-box" role="alert">
      {error.message}
      {error.details?.length > 0 && (
        <ul>{error.details.map((d, i) => <li key={i}>{d.message}{d.field && d.field !== 'body' ? ` (${d.field})` : ''}</li>)}</ul>
      )}
    </div>
  )
}

export function Loader({ query, children }) {
  if (query.isLoading) return <Spinner />
  if (query.error) {
    if (query.error.status === 404) return <Empty title="Not found">This page doesn't exist or you don't have access to it.</Empty>
    return <ErrorBox error={query.error} />
  }
  return children(query.data)
}

export function Field({ label, hint, error, children }) {
  const id = useId()
  const single = isValidElement(children) && ['input', 'textarea', 'select'].includes(children.type)
  return (
    <div className="field">
      {label && <label htmlFor={single ? children.props.id || id : undefined}>{label} {hint && <span className="hint">· {hint}</span>}</label>}
      {single && !children.props.id ? cloneElement(children, { id }) : children}
      {error && <div className="err">{error}</div>}
    </div>
  )
}

export function Status({ value }) {
  const words = { pending: 'In review', accepted: 'Accepted', waitlisted: 'Waitlisted', rejected: 'Not accepted',
    withdrawn: 'Withdrawn', draft: 'Draft', published: 'Open', closed: 'Closed' }
  return <span className={`pill ${value}`}><span>{words[value] || value}</span></span>
}

export function Tags({ tags = [] }) {
  return <div>{tags.map((t) => <span className="tag" key={t}>{t}</span>)}</div>
}

export function SectionTitle({ children, right }) {
  return (
    <div className="section-title">
      <h2>{children}</h2>
      <div className="spacer" />
      {right}
    </div>
  )
}

export function Stat({ n, label }) {
  return (
    <div className="card flat stat">
      <div className="n">{n ?? '–'}</div>
      <div className="l">{label}</div>
    </div>
  )
}

export function formatDate(d, opts = { day: 'numeric', month: 'short', year: 'numeric' }) {
  if (!d) return ''
  return new Date(d.length === 10 ? d + 'T00:00:00' : d).toLocaleDateString(undefined, opts)
}

export function timeAgo(iso) {
  const s = (Date.now() - new Date(iso).getTime()) / 1000
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return formatDate(iso, { day: 'numeric', month: 'short' })
}

const ToastContext = createContext(() => {})

export function ToastProvider({ children }) {
  const [items, setItems] = useState([])
  const push = useCallback((text, kind = 'ok') => {
    const id = Math.random()
    setItems((xs) => [...xs, { id, text, kind }])
    setTimeout(() => setItems((xs) => xs.filter((x) => x.id !== id)), 3200)
  }, [])
  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="toast-wrap" aria-live="polite">
        {items.map((t) => <div key={t.id} className={`toast ${t.kind}`}>{t.text}</div>)}
      </div>
    </ToastContext.Provider>
  )
}

export const useToast = () => useContext(ToastContext)

export function useNotify() {
  const toast = useToast()
  return {
    ok: (res) => res?.message && toast(res.message),
    err: (e) => toast(e.message, 'error'),
  }
}
