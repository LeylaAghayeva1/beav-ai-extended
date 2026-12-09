import { useState } from 'react'
import { Link } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { api, fetchData } from '../api'
import { useAuth } from '../auth'
import { Empty, Loader, SectionTitle, Spinner, Status, Tags, formatDate } from '../components/ui'

export function FormCard({ f, reason }) {
  return (
    <Link to={`/forms/${f.id}`} className="card link">
      <div className="row between">
        <span className="small muted">{f.org_name}</span>
        {f.my_status ? <Status value={f.my_status} /> : null}
      </div>
      <h3 style={{ marginTop: 6 }}>{f.title}</h3>
      <div className="card-meta">
        {f.event_date && <span>📅 {formatDate(f.event_date)}</span>}
        {f.location && <span>📍 {f.location}</span>}
        {f.capacity && <span>{f.spots_left > 0 ? `${f.spots_left} spots left` : 'Full · waitlist'}</span>}
      </div>
      {reason && <p className="small" style={{ background: 'var(--blue)', borderRadius: 10, padding: '6px 10px' }}>✨ {reason}</p>}
      <Tags tags={f.tags} />
    </Link>
  )
}

export function GroupCard({ g, reason }) {
  return (
    <Link to={`/groups/${g.id}`} className="card link">
      <span className="small muted">{g.org_name} · group</span>
      <h3 style={{ marginTop: 6 }}>{g.name}</h3>
      <div className="card-meta"><span>👥 {g.members} member{g.members === 1 ? '' : 's'}</span>{g.joined && <span>· joined</span>}</div>
      {reason && <p className="small" style={{ background: 'var(--blue)', borderRadius: 10, padding: '6px 10px' }}>✨ {reason}</p>}
      {g.description && <p className="small muted">{g.description}</p>}
      <Tags tags={g.tags} />
    </Link>
  )
}

export default function Discover() {
  const { user } = useAuth()
  const [q, setQ] = useState('')
  const [tag, setTag] = useState('')
  const [page, setPage] = useState(1)
  const recs = useQuery({ queryKey: ['recommendations'], queryFn: () => api.get('/me/recommendations') })
  const tags = useQuery({ queryKey: ['tags'], queryFn: () => fetchData('/forms/tags') })
  const forms = useQuery({
    queryKey: ['forms', q, tag, page],
    queryFn: () => api.get(`/forms?q=${encodeURIComponent(q)}&tag=${encodeURIComponent(tag)}&page=${page}&perPage=9`),
    placeholderData: keepPreviousData,
  })

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Hi, {user.display_name.split(' ')[0]} 👋</h1>
          <p className="muted">Find something good to do this week.</p>
        </div>
      </div>

      <SectionTitle right={recs.data && <span className="small muted">{recs.data.meta.provider === 'claude' ? 'AI picks by Claude' : 'Picked from your interests'}</span>}>
        Recommended for you
      </SectionTitle>
      {recs.isLoading ? <Spinner /> : !recs.data?.data.length ? (
        <div className="notice warn small">
          Add interests and skills to <Link to="/profile">your profile</Link> to get better recommendations.
        </div>
      ) : (
        <>
          {!user.interests.length && (
            <p className="small muted">Tip: add interests to <Link to="/profile">your profile</Link> for better picks.</p>
          )}
          <div className="grid">
            {recs.data.data.slice(0, 3).map((i) => i.type === 'form'
              ? <FormCard key={`f${i.id}`} f={i} reason={i.reason} />
              : <GroupCard key={`g${i.id}`} g={i} reason={i.reason} />)}
          </div>
        </>
      )}

      <SectionTitle>All opportunities</SectionTitle>
      <div className="row" style={{ marginBottom: 12 }}>
        <input className="search" placeholder="Search by title, place…" value={q} onChange={(e) => { setQ(e.target.value); setPage(1) }} />
      </div>
      <div style={{ marginBottom: 16 }}>
        {(tags.data || []).map((t) => (
          <button key={t} className={`tag ${tag === t ? 'on' : ''}`} onClick={() => { setTag(tag === t ? '' : t); setPage(1) }}>{t}</button>
        ))}
      </div>
      <Loader query={forms}>
        {(res) => res.data.length === 0 ? <Empty title="Nothing found">Try another word or tag.</Empty> : (
          <>
            <div className="grid">{res.data.map((f) => <FormCard key={f.id} f={f} />)}</div>
            {res.meta.pages > 1 && (
              <div className="row" style={{ justifyContent: 'center', marginTop: 20 }}>
                <button className="btn-sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>← Previous</button>
                <span className="small muted">Page {page} of {res.meta.pages}</span>
                <button className="btn-sm" disabled={page >= res.meta.pages} onClick={() => setPage(page + 1)}>Next →</button>
              </div>
            )}
          </>
        )}
      </Loader>
    </>
  )
}
