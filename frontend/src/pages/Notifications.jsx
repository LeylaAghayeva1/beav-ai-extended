import { useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api'
import { Empty, Loader, timeAgo } from '../components/ui'

export default function Notifications() {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const query = useQuery({ queryKey: ['notifications', 'list'], queryFn: () => api.get('/notifications?limit=50'), refetchInterval: 20_000 })
  const done = () => qc.invalidateQueries({ queryKey: ['notifications'] })
  const readAll = useMutation({ mutationFn: () => api.post('/notifications/read-all'), onSuccess: done })
  const open = useMutation({
    mutationFn: (n) => (n.read ? Promise.resolve() : api.post(`/notifications/${n.id}/read`)),
    onSuccess: (_, n) => { done(); if (n.link) navigate(n.link) },
  })
  return (
    <div className="narrow">
      <div className="page-head">
        <h1>Notifications</h1>
        <button className="btn-sm" onClick={() => readAll.mutate()} disabled={!query.data?.meta.unread}>Mark all as read</button>
      </div>
      <Loader query={query}>
        {(res) => res.data.length === 0 ? <Empty title="All quiet">Updates about your applications and groups will show up here.</Empty> : (
          <div className="stack">
            {res.data.map((n) => (
              <button key={n.id} className="card" onClick={() => open.mutate(n)}
                style={{ width: '100%', textAlign: 'left', display: 'block', borderRadius: 'var(--radius)', fontWeight: 400,
                  borderColor: n.read ? 'var(--line)' : 'var(--blue-mid)', background: n.read ? 'var(--surface)' : '#FAFCFE' }}>
                <div className="row between">
                  <b>{!n.read && '● '}{n.title}</b>
                  <span className="small muted">{timeAgo(n.created_at)}</span>
                </div>
                {n.body && <div className="small muted" style={{ marginTop: 4 }}>{n.body}</div>}
              </button>
            ))}
          </div>
        )}
      </Loader>
    </div>
  )
}
