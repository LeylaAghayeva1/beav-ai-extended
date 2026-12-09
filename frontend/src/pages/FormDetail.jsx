import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, fetchData } from '../api'
import { useAuth } from '../auth'
import QuestionField, { answerText } from '../components/QuestionField'
import { ErrorBox, Loader, Status, Tags, formatDate, useNotify } from '../components/ui'

function ApplyForm({ form, existing, onDone }) {
  const [answers, setAnswers] = useState(existing?.answers || {})
  const notify = useNotify()
  const m = useMutation({
    mutationFn: () => existing && existing.status !== 'withdrawn'
      ? api.put(`/submissions/${existing.id}`, { answers })
      : api.post(`/forms/${form.id}/submissions`, { answers }),
    onSuccess: (res) => { notify.ok(res); onDone() },
  })
  const fieldErr = (id) => m.error?.details?.find((d) => d.field === `answers.${id}`)?.message
  return (
    <form onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
      {m.error && !m.error.details.length && <ErrorBox error={m.error} />}
      {form.questions.map((q) => (
        <QuestionField key={q.id} q={q} value={answers[q.id]} error={fieldErr(q.id)}
          onChange={(v) => setAnswers({ ...answers, [q.id]: v })} />
      ))}
      <button className="btn-primary" disabled={m.isPending}>{existing && existing.status !== 'withdrawn' ? 'Save answers' : 'Send application'}</button>
    </form>
  )
}

export default function FormDetail() {
  const { id } = useParams()
  const { user } = useAuth()
  const qc = useQueryClient()
  const notify = useNotify()
  const [editing, setEditing] = useState(false)
  const query = useQuery({ queryKey: ['form', id], queryFn: () => fetchData(`/forms/${id}`) })
  const refresh = () => {
    setEditing(false)
    qc.invalidateQueries({ queryKey: ['form', id] })
    qc.invalidateQueries({ queryKey: ['forms'] })
    qc.invalidateQueries({ queryKey: ['my-submissions'] })
    qc.invalidateQueries({ queryKey: ['recommendations'] })
  }
  const withdraw = useMutation({
    mutationFn: (sid) => api.post(`/submissions/${sid}/withdraw`),
    onSuccess: (r) => { notify.ok(r); refresh() }, onError: notify.err,
  })

  return (
    <Loader query={query}>
      {(f) => {
        const mine = f.my_submission
        const active = mine && mine.status !== 'withdrawn'
        const canApply = user.account_type === 'volunteer' && f.status === 'published'
        return (
          <div className="grid-2">
            <div>
              <p className="small muted">{f.org_name}</p>
              <h1>{f.title}</h1>
              <div className="card-meta" style={{ fontSize: '.95rem' }}>
                <Status value={f.status} />
                {f.event_date && <span>📅 {formatDate(f.event_date)}</span>}
                {f.location && <span>📍 {f.location}</span>}
                {f.capacity && <span>👥 {f.taken}/{f.capacity} taken</span>}
              </div>
              <Tags tags={f.tags} />
              {f.description && <p style={{ whiteSpace: 'pre-line', marginTop: 12 }}>{f.description}</p>}

              {canApply && (!active || editing) && (
                <div className="card" style={{ marginTop: 20 }}>
                  <h2>{active ? 'Edit your answers' : 'Apply'}</h2>
                  {f.capacity && f.spots_left === 0 && !active && (
                    <div className="notice warn small" style={{ marginBottom: 12 }}>This form is full. If you apply, you'll join the waitlist.</div>
                  )}
                  <ApplyForm form={f} existing={mine} onDone={refresh} />
                </div>
              )}
              {f.status === 'closed' && !active && <div className="notice warn" style={{ marginTop: 20 }}>Registration is closed.</div>}
            </div>

            <aside className="stack">
              {active && (
                <div className="card">
                  <h3>Your application</h3>
                  <div style={{ margin: '8px 0 12px' }}><Status value={mine.status} /></div>
                  {mine.note && <p className="small"><b>Note from the organizers:</b> {mine.note}</p>}
                  {!editing && f.questions.map((q) => (
                    <div key={q.id} className="small" style={{ marginBottom: 6 }}>
                      <span className="muted">{q.label}</span><br />{answerText(q, mine.answers[q.id])}
                    </div>
                  ))}
                  <div className="row" style={{ marginTop: 12 }}>
                    {f.status === 'published' && !['rejected'].includes(mine.status) && !editing && (
                      <button className="btn-sm" onClick={() => setEditing(true)}>Edit answers</button>
                    )}
                    <button className="btn-sm btn-ghost btn-danger" disabled={withdraw.isPending}
                      onClick={() => confirm('Withdraw your application?') && withdraw.mutate(mine.id)}>Withdraw</button>
                  </div>
                </div>
              )}
              {mine?.status === 'withdrawn' && <div className="notice warn small">You withdrew your application. You can apply again while the form is open.</div>}
              {f.can_manage && (
                <div className="card flat">
                  <h3>You manage this form</h3>
                  <Link to={`/org/${f.org_id}/forms/${f.id}`} className="btn btn-sm btn-primary">Open applications</Link>
                </div>
              )}
              <ErrorBox error={query.error} />
            </aside>
          </div>
        )
      }}
    </Loader>
  )
}
