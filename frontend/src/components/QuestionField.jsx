import { Field } from './ui'

export default function QuestionField({ q, value, onChange, error }) {
  const label = <>{q.label}{q.required && <span style={{ color: 'var(--bad)' }}> *</span>}</>
  let input
  switch (q.type) {
    case 'long_text':
      input = <textarea value={value ?? ''} onChange={(e) => onChange(e.target.value)} maxLength={3000} />
      break
    case 'number':
      input = <input type="number" value={value ?? ''} onChange={(e) => onChange(e.target.value === '' ? null : Number(e.target.value))} />
      break
    case 'yes_no':
      input = (
        <div className="row">
          {[['Yes', true], ['No', false]].map(([l, v]) => (
            <label key={l} className="choice"><input type="radio" name={q.id} checked={value === v} onChange={() => onChange(v)} />{l}</label>
          ))}
        </div>
      )
      break
    case 'single_choice':
      input = q.options.map((o) => (
        <label key={o} className="choice"><input type="radio" name={q.id} checked={value === o} onChange={() => onChange(o)} />{o}</label>
      ))
      break
    case 'multi_choice': {
      const list = Array.isArray(value) ? value : []
      input = q.options.map((o) => (
        <label key={o} className="choice">
          <input type="checkbox" checked={list.includes(o)}
            onChange={(e) => onChange(e.target.checked ? [...list, o] : list.filter((x) => x !== o))} />{o}
        </label>
      ))
      break
    }
    default:
      input = <input value={value ?? ''} onChange={(e) => onChange(e.target.value)} maxLength={200} />
  }
  return <Field label={label} error={error}>{input}</Field>
}

export function answerText(q, v) {
  if (v === undefined || v === null || v === '') return '—'
  if (q?.type === 'yes_no') return v ? 'Yes' : 'No'
  if (Array.isArray(v)) return v.join(', ')
  return String(v)
}
