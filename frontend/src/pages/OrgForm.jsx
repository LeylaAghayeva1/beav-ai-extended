import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useOutletContext, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, fetchData } from '../api'
import { answerText } from '../components/QuestionField'
import { BarList } from '../components/charts'
import { Empty, ErrorBox, Field, Loader, Spinner, Status, Tags, formatDate, timeAgo, useNotify } from '../components/ui'

const TYPES = [
  ['short_text', 'Short answer'], ['long_text', 'Paragraph'], ['single_choice', 'One choice'],
  ['multi_choice', 'Several choices'], ['yes_no', 'Yes / No'], ['number', 'Number'],
]
// Same idea as the server's privacy filter: the AI never asks for these.
const PRIVATE_INFO = /\b(e-?mail|phone|mobile|whatsapp|passport|national id|id number|social security|ssn|credit card|card number|home address)\b/i
const isChoice = (t) => t === 'single_choice' || t === 'multi_choice'


function Editor({ org, initial, aiDraft, skipped = [], onRestart }) {
  const editing = !!initial?.id   // an AI draft has no id yet: it is saved as a new form
  const navigate = useNavigate()
  const qc = useQueryClient()
  const notify = useNotify()
  const [f, setF] = useState(() => ({
    title: initial?.title || '', description: initial?.description || '', location: initial?.location || '',
    event_date: initial?.event_date || '', capacity: initial?.capacity ?? '', tags: (initial?.tags || []).join(', '),
  }))
  const [qs, setQs] = useState(() => (initial?.questions || [{ id: 'q1', label: '', type: 'short_text', required: true, options: [] }])
    .map((q) => ({ ...q, optionsText: (q.options || []).join('\n') })))
  const setQ = (i, patch) => setQs(qs.map((q, j) => (j === i ? { ...q, ...patch } : q)))
  const move = (i, d) => { const c = [...qs]; [c[i], c[i + d]] = [c[i + d], c[i]]; setQs(c) }
  const addQ = () => {
    const n = Math.max(0, ...qs.map((q) => Number(q.id.replace(/\D/g, '')) || 0)) + 1
    setQs([...qs, { id: `q${n}`, label: '', type: 'short_text', required: false, optionsText: '' }])
  }
  const save = useMutation({
    mutationFn: () => {
      const body = {
        title: f.title, description: f.description, location: f.location,
        event_date: f.event_date || null, capacity: f.capacity === '' ? null : Number(f.capacity),
        tags: f.tags.split(',').map((t) => t.trim()).filter(Boolean),
        questions: qs.map(({ id, label, type, required, optionsText }) => ({
          id, label, type, required, options: isChoice(type) ? optionsText.split('\n').map((o) => o.trim()).filter(Boolean) : [],
        })),
      }
      return editing ? api.put(`/forms/${initial.id}`, body) : api.post(`/organizations/${org.id}/forms`, body)
    },
    onSuccess: (r) => {
      notify.ok(r)
      qc.invalidateQueries({ queryKey: ['org-forms', org.id] })
      qc.invalidateQueries({ queryKey: ['form', String(r.data.id)] })
      navigate(`/org/${org.id}/forms/${r.data.id}`)
    },
  })
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })

  return (
    <form onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
      <div className="row between" style={{ marginBottom: 14 }}>
        <h2 style={{ margin: 0 }}>{editing ? `Edit “${initial.title}”` : 'New registration form'}</h2>
        {initial?.status === 'published' && <span className="small muted">Applicants will be notified about changes.</span>}
      </div>
      {aiDraft && (
        <div className="notice" style={{ marginBottom: 14 }} role="status">
          <b>AI draft.</b> {aiDraft === 'claude' ? 'Written by Claude.' : 'Built-in template (no AI key is set).'} Nothing is saved yet:
          read every question, change what you need, then press “Save form”.
          {skipped.length > 0 && <> <b>Left out on purpose:</b> {skipped.join(', ')}. To protect applicants’ privacy, the AI never asks for contact or ID details.</>}
          {onRestart && <> <button type="button" className="btn-sm btn-ghost" onClick={() => { if (window.confirm('Start over? This draft and your edits will be lost.')) onRestart() }}>Start over</button></>}
        </div>
      )}
      <ErrorBox error={save.error} />
      <div className="grid-2">
        <div className="card">
          <Field label="Title"><input value={f.title} onChange={set('title')} required minLength={3} placeholder="e.g. Caspian Beach Cleanup" /></Field>
          <Field label="Description"><textarea value={f.description} onChange={set('description')} placeholder="What will volunteers do? What should they bring?" /></Field>
          <div className="row" style={{ alignItems: 'flex-start' }}>
            <div style={{ flex: 2, minWidth: 180 }}><Field label="Location"><input value={f.location} onChange={set('location')} /></Field></div>
            <div style={{ flex: 1, minWidth: 140 }}><Field label="Date"><input type="date" value={f.event_date} onChange={set('event_date')} /></Field></div>
            <div style={{ flex: 1, minWidth: 110 }}><Field label="Spots" hint="optional"><input type="number" min="1" value={f.capacity} onChange={set('capacity')} /></Field></div>
          </div>
          <Field label="Tags" hint="comma separated, helps recommendations"><input value={f.tags} onChange={set('tags')} placeholder="environment, outdoors" /></Field>
        </div>
        <div className="card flat" style={{ alignSelf: 'start' }}>
          <h3>Tips</h3>
          <p className="small muted" style={{ margin: 0 }}>Ask only what you really need: less personal data is safer for everyone.
            Choice questions give you charts and a better AI summary. Forms are saved as drafts until you publish them.</p>
        </div>
      </div>

      <h2 style={{ marginTop: 24 }}>Questions</h2>
      {qs.map((q, i) => (
        <div className="q-card" key={q.id}>
          <div className="q-grid">
            <Field label={`Question ${i + 1}`}><input value={q.label} onChange={(e) => setQ(i, { label: e.target.value })} required placeholder="Your question" /></Field>
            <Field label="Type">
              <select value={q.type} onChange={(e) => setQ(i, { type: e.target.value })}>
                {TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            </Field>
          </div>
          {isChoice(q.type) && (
            <Field label="Options" hint="one per line, at least 2">
              <textarea value={q.optionsText} onChange={(e) => setQ(i, { optionsText: e.target.value })} style={{ minHeight: 70 }} placeholder={'Morning\nAfternoon'} />
            </Field>
          )}
          <div className="row">
            <label className="row" style={{ margin: 0, fontWeight: 600 }}>
              <input type="checkbox" checked={q.required} onChange={(e) => setQ(i, { required: e.target.checked })} /> Required
            </label>
            <div className="spacer" />
            <button type="button" className="btn-sm btn-ghost" disabled={i === 0} onClick={() => move(i, -1)} aria-label="Move up">↑</button>
            <button type="button" className="btn-sm btn-ghost" disabled={i === qs.length - 1} onClick={() => move(i, 1)} aria-label="Move down">↓</button>
            <button type="button" className="btn-sm btn-ghost btn-danger" onClick={() => setQs(qs.filter((_, j) => j !== i))}>Remove</button>
          </div>
        </div>
      ))}
      <div className="row" style={{ marginTop: 10 }}>
        <button type="button" onClick={addQ}>+ Add question</button>
        <div className="spacer" />
        <Link to={`/org/${org.id}/forms`} className="btn btn-ghost">Cancel</Link>
        <button className="btn-primary" disabled={save.isPending}>{save.isPending ? 'Saving…' : 'Save form'}</button>
      </div>
    </form>
  )
}

const OPEN_ENDED = [['none', 'No open questions'], ['some', 'A few'], ['many', 'Many']]
const emptyChoice = () => ({ label: '', optionsText: '' })

function ChoosePath({ onPick }) {
  return (
    <div>
      <h2>New registration form</h2>
      <p className="muted">How would you like to start?</p>
      <div className="grid">
        <button type="button" className="card link" style={{ textAlign: 'left' }} onClick={() => onPick('manual')}>
          <h3>Create manually</h3>
          <p className="small muted" style={{ margin: 0 }}>Write each question yourself. Full control from the first line.</p>
        </button>
        <button type="button" className="card link" style={{ textAlign: 'left' }} onClick={() => onPick('ai')}>
          <h3>Generate with AI</h3>
          <p className="small muted" style={{ margin: 0 }}>Answer a few questions about your event. AI drafts the form, and you edit it before saving.</p>
        </button>
      </div>
    </div>
  )
}

function AiQuestionnaire({ org, saved, onDraft, onBack }) {
  const [topic, setTopic] = useState(saved?.topic ?? '')
  const [goal, setGoal] = useState(saved?.goal ?? '')
  const [info, setInfo] = useState(saved?.info ?? '')
  const [openEnded, setOpenEnded] = useState(saved?.openEnded ?? 'some')
  const [choices, setChoices] = useState(saved?.choices ?? [])
  const busy = useRef(false)
  const [tooShort, setTooShort] = useState(false)
  const first = useRef(null)
  useEffect(() => { first.current?.focus() }, [])
  const setChoice = (i, patch) => setChoices(choices.map((c, j) => (j === i ? { ...c, ...patch } : c)))
  const lines = (t) => t.split('\n').map((x) => x.trim()).filter(Boolean)
  const make = useMutation({
    mutationFn: () => api.post(`/organizations/${org.id}/forms/ai-draft`, {
      topic: topic.trim(), goal: goal.trim(), info_needed: lines(info), open_ended: openEnded,
      choice_questions: choices.filter((c) => c.label.trim()).map((c) => ({ label: c.label.trim(), options: lines(c.optionsText) })),
    }),
    onSuccess: (r) => {
      const skipped = [...lines(info), ...choices.map((c) => c.label.trim())].filter((x) => PRIVATE_INFO.test(x))
      onDraft({ ...r.data, skipped }, { topic, goal, info, openEnded, choices })
    },
    onSettled: () => { busy.current = false },
  })
  return (
    <form onSubmit={(e) => {
      e.preventDefault()
      if (busy.current) return
      if (topic.trim().length < 3) { setTooShort(true); first.current?.focus(); return }
      setTooShort(false)
      busy.current = true
      make.mutate()
    }}>
      <div className="row between" style={{ marginBottom: 14 }}>
        <h2 style={{ margin: 0 }}>Generate a form with AI</h2>
        <button type="button" className="btn-ghost" onClick={onBack}>← Back</button>
      </div>
      <p className="muted small">Tell us what you need. The AI only sees these answers, never names or accounts.</p>
      <ErrorBox error={make.error} />
      {tooShort && <p className="error-box" role="alert">Please describe the form in at least 3 characters.</p>}
      <div className="card">
        <Field label="What is this form about?" hint="required">
          <input ref={first} value={topic} onChange={(e) => setTopic(e.target.value)} required maxLength={300} placeholder="e.g. Beach cleanup on Saturday morning" />
        </Field>
        <Field label="What do you want to learn from applicants?" hint="your main goal">
          <textarea value={goal} onChange={(e) => setGoal(e.target.value)} maxLength={600} aria-describedby="goal-count" placeholder="e.g. How many people can come and what they can bring" />
        </Field>
        {goal.length > 500 && <p id="goal-count" className="small muted" style={{ marginTop: -8 }}>{goal.length}/600 characters</p>}
        <Field label="Which information do you need?" hint="one per line">
          <textarea value={info} onChange={(e) => setInfo(e.target.value)} style={{ minHeight: 80 }} placeholder={'Full name\nT-shirt size\nAvailable hours'} />
        </Field>
        <Field label="Open-ended questions (free text)?">
          <div className="segmented">
            {OPEN_ENDED.map(([v, l]) => <button type="button" key={v} aria-pressed={openEnded === v} className={openEnded === v ? 'on' : ''} onClick={() => setOpenEnded(v)}>{l}</button>)}
          </div>
        </Field>
        <h3 style={{ marginTop: 16 }}>Multiple-choice questions you want <span className="hint small muted">· optional</span></h3>
        {choices.map((c, i) => (
          <div className="q-card" key={i}>
            <Field label={`Question ${i + 1}`}>
              <input value={c.label} onChange={(e) => setChoice(i, { label: e.target.value })} placeholder="e.g. Which shift can you join?" />
            </Field>
            <Field label="Answer options" hint="one per line, at least 2">
              <textarea value={c.optionsText} onChange={(e) => setChoice(i, { optionsText: e.target.value })} style={{ minHeight: 64 }} placeholder={'Morning\nAfternoon'} />
            </Field>
            <button type="button" className="btn-sm btn-ghost btn-danger" onClick={() => setChoices(choices.filter((_, j) => j !== i))}>Remove</button>
          </div>
        ))}
        {choices.length < 5 && <button type="button" onClick={() => setChoices([...choices, emptyChoice()])}>+ Add a multiple-choice question</button>}
      </div>
      <div className="row" style={{ marginTop: 12 }}>
        <div className="spacer" />
        <button className="btn-primary" disabled={make.isPending} aria-busy={make.isPending}>{make.isPending ? 'Drafting…' : 'Generate draft'}</button>
      </div>
    </form>
  )
}

export function FormEditor() {
  const { org } = useOutletContext()
  const { formId } = useParams()
  const [mode, setMode] = useState(null)      // null (choose) | 'manual' | 'ai'
  const [draft, setDraft] = useState(null)    // {provider, draft} from the AI
  const [saved, setSaved] = useState(null)    // questionnaire answers, kept when the user goes back
  useEffect(() => {
    if (formId || !(mode === 'ai' || draft)) return
    const warn = (e) => { e.preventDefault(); e.returnValue = '' }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [formId, mode, draft])
  const query = useQuery({ queryKey: ['form', formId], queryFn: () => fetchData(`/forms/${formId}`), enabled: !!formId })
  if (formId) return <Loader query={query}>{(f) => <Editor org={org} initial={f} />}</Loader>
  if (draft) {
    return <Editor key={JSON.stringify(draft.draft)} org={org} initial={draft.draft} aiDraft={draft.provider} skipped={draft.skipped}
      onRestart={() => { setDraft(null); setMode('ai') }} />
  }
  if (mode === 'manual') return <Editor org={org} />
  if (mode === 'ai') return <AiQuestionnaire org={org} saved={saved} onDraft={(d, answers) => { setSaved(answers); setDraft(d) }} onBack={() => setMode(null)} />
  return <ChoosePath onPick={setMode} />
}

function Application({ s, questions, canReview, onSaved }) {
  const [open, setOpen] = useState(false)
  const [status, setStatus] = useState(s.status)
  const [note, setNote] = useState(s.note)
  const notify = useNotify()
  const save = useMutation({
    mutationFn: () => api.patch(`/submissions/${s.id}`, { status, note }),
    onSuccess: (r) => { notify.ok(r); onSaved() }, onError: notify.err,
  })
  const a = s.applicant
  return (
    <div className="card flat" style={{ padding: 0 }}>
      <button onClick={() => setOpen(!open)} style={{ width: '100%', border: 0, borderRadius: 'var(--radius)', background: 'transparent', padding: '14px 18px', fontWeight: 400 }}>
        <div className="row" style={{ width: '100%' }}>
          <b>{a.display_name}</b>
          <span className="small muted">{a.city}</span>
          <div className="spacer" />
          <span className="small muted">{timeAgo(s.created_at)}</span>
          <Status value={s.status} />
          <span className="muted">{open ? '▴' : '▾'}</span>
        </div>
      </button>
      {open && (
        <div style={{ padding: '0 18px 18px' }} className="grid-2">
          <div>
            {questions.map((q) => (
              <div key={q.id} style={{ marginBottom: 10 }}>
                <div className="small muted">{q.label}</div>
                <div style={{ whiteSpace: 'pre-line' }}>{answerText(q, s.answers[q.id])}</div>
              </div>
            ))}
          </div>
          <div className="stack">
            <div className="small">
              {a.bio && <p>{a.bio}</p>}
              {a.interests.length > 0 && <><span className="muted">Interests</span><Tags tags={a.interests} /></>}
              {a.skills.length > 0 && <><span className="muted">Skills</span><Tags tags={a.skills} /></>}
            </div>
            {canReview && s.status !== 'withdrawn' && (
              <div>
                <Field label="Decision">
                  <select value={status} onChange={(e) => setStatus(e.target.value)}>
                    <option value="pending">In review</option><option value="accepted">Accept</option>
                    <option value="waitlisted">Waitlist</option><option value="rejected">Decline</option>
                  </select>
                </Field>
                <Field label="Note to volunteer" hint="optional"><textarea value={note} onChange={(e) => setNote(e.target.value)} style={{ minHeight: 60 }} /></Field>
                <button className="btn-primary btn-sm" disabled={save.isPending || (status === s.status && note === s.note)} onClick={() => save.mutate()}>Save & notify</button>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

function AiSummary({ form }) {
  const qc = useQueryClient()
  const notify = useNotify()
  const query = useQuery({ queryKey: ['summary', form.id], queryFn: () => fetchData(`/forms/${form.id}/ai-summary`) })
  const gen = useMutation({
    mutationFn: () => api.post(`/forms/${form.id}/ai-summary`),
    onSuccess: (r) => { notify.ok(r); qc.setQueryData(['summary', form.id], r.data) }, onError: notify.err,
  })
  const pdf = useMutation({
    mutationFn: () => api.download(`/forms/${form.id}/ai-summary.pdf`, `beav-summary-${form.id}.pdf`), onError: notify.err,
  })
  const s = query.data
  const list = (title, items) => items?.length > 0 && (<><h3 style={{ marginTop: 16 }}>{title}</h3><ul style={{ margin: 0, paddingLeft: 18 }}>{items.map((x, i) => <li key={i}>{x}</li>)}</ul></>)
  return (
    <div className="card">
      <div className="row between">
        <div>
          <h2 style={{ margin: 0 }}>AI summary</h2>
          <p className="small muted" style={{ margin: 0 }}>Common interests, skills and preferences across applicants. Names are never sent to the AI.</p>
        </div>
        <div className="row">
          <button className="btn-primary" disabled={gen.isPending} onClick={() => gen.mutate()}>{gen.isPending ? 'Thinking…' : s ? 'Refresh' : 'Generate'}</button>
          {s && <button disabled={pdf.isPending} onClick={() => pdf.mutate()}>⬇ Export PDF</button>}
        </div>
      </div>
      {query.isLoading || gen.isPending ? <Spinner /> : !s ? <p className="muted" style={{ marginTop: 14 }}>No summary yet.</p> : (
        <div style={{ marginTop: 14 }}>
          <p className="small muted">{s.provider === 'claude' ? 'Written by Claude' : 'Built-in analysis'} · {timeAgo(s.created_at)}</p>
          <p style={{ fontSize: '1.05rem' }}>{s.overview}</p>
          {list('Preferences', s.preferences)}
          {list('What volunteers wrote', s.highlights)}
          {list('Suggestions', s.suggestions)}
          {(s.common_interests?.length > 0 || s.common_skills?.length > 0) && (
            <div className="grid" style={{ marginTop: 16 }}>
              {s.common_interests?.length > 0 && <div><h3>Common interests</h3><BarList items={s.common_interests} /></div>}
              {s.common_skills?.length > 0 && <div><h3>Common skills</h3><BarList items={s.common_skills} /></div>}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export function FormReview() {
  const { org } = useOutletContext()
  const { formId } = useParams()
  const qc = useQueryClient()
  const notify = useNotify()
  const [filter, setFilter] = useState('')
  const [view, setView] = useState('applications')
  const form = useQuery({ queryKey: ['form', formId], queryFn: () => fetchData(`/forms/${formId}`) })
  const subs = useQuery({ queryKey: ['subs', formId, filter], queryFn: () => fetchData(`/forms/${formId}/submissions?status=${filter}`) })
  const stats = useQuery({ queryKey: ['form-stats', formId], queryFn: () => fetchData(`/forms/${formId}/analytics`), enabled: view === 'answers' })
  const refresh = () => ['form', 'subs', 'form-stats', 'org-forms', 'analytics'].forEach((k) => qc.invalidateQueries({ queryKey: [k] }))
  const act = useMutation({ mutationFn: (a) => api.post(`/forms/${formId}/${a}`), onSuccess: (r) => { notify.ok(r); refresh() }, onError: notify.err })
  const canManage = org.permissions.includes('manage_forms')
  const canReview = org.permissions.includes('review')

  return (
    <Loader query={form}>
      {(f) => (
        <>
          <div className="row between" style={{ marginBottom: 18 }}>
            <div>
              <Link to={`/org/${org.id}/forms`} className="small">← Forms</Link>
              <h2 style={{ margin: '4px 0' }}>{f.title}</h2>
              <div className="card-meta" style={{ margin: 0 }}>
                <Status value={f.status} />
                {f.event_date && <span>📅 {formatDate(f.event_date)}</span>}
                {f.capacity && <span>👥 {f.taken}/{f.capacity} spots taken</span>}
              </div>
            </div>
            <div className="row">
              {f.status !== 'draft' && <Link to={`/forms/${f.id}`} className="btn btn-sm btn-ghost">Public page</Link>}
              {canManage && f.status !== 'closed' && <Link to={`/org/${org.id}/forms/${f.id}/edit`} className="btn btn-sm">Edit</Link>}
              {canManage && f.status !== 'published' && <button className="btn-sm btn-primary" onClick={() => act.mutate('publish')}>{f.status === 'closed' ? 'Reopen' : 'Publish'}</button>}
              {canManage && f.status === 'published' && <button className="btn-sm" onClick={() => confirm('Close registration?') && act.mutate('close')}>Close</button>}
            </div>
          </div>

          <div className="segmented" style={{ marginBottom: 16 }}>
            {[['applications', 'Applications'], ['answers', 'Answers at a glance'], ['ai', 'AI summary']].map(([v, l]) => (
              <button key={v} className={view === v ? 'on' : ''} onClick={() => setView(v)}>{l}</button>
            ))}
          </div>

          {view === 'applications' && (
            <>
              <div style={{ marginBottom: 12 }}>
                {[['', 'All'], ['pending', 'In review'], ['accepted', 'Accepted'], ['waitlisted', 'Waitlisted'], ['rejected', 'Declined'], ['withdrawn', 'Withdrawn']].map(([v, l]) => (
                  <button key={v} className={`tag ${filter === v ? 'on' : ''}`} onClick={() => setFilter(v)}>{l}</button>
                ))}
              </div>
              {!canReview ? <ErrorBox error={{ message: 'Your role cannot review applications.' }} /> : (
                <Loader query={subs}>
                  {(rows) => rows.length === 0 ? <div className="card"><Empty title="No applications here yet" /></div> : (
                    <div className="stack">{rows.map((s) => <Application key={s.id} s={s} questions={f.questions} canReview={canReview} onSaved={refresh} />)}</div>
                  )}
                </Loader>
              )}
            </>
          )}

          {view === 'answers' && (
            <Loader query={stats}>
              {(st) => st.applications === 0 ? <div className="card"><Empty title="No answers yet" /></div> : (
                <div className="grid">
                  {st.questions.map((q) => (
                    <div className="card" key={q.id}>
                      <h3>{q.label}</h3>
                      <p className="small muted">{q.answered} answer{q.answered === 1 ? '' : 's'}</p>
                      {q.options ? <BarList items={q.options} /> : q.number ? (
                        <p>Average <b>{q.number.avg}</b> · min {q.number.min} · max {q.number.max}</p>
                      ) : <p className="small muted">Text answers: open the applications or the AI summary.</p>}
                    </div>
                  ))}
                </div>
              )}
            </Loader>
          )}

          {view === 'ai' && <AiSummary form={f} />}
        </>
      )}
    </Loader>
  )
}
