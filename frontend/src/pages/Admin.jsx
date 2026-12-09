import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, fetchData } from '../api'
import { Empty, Loader, SectionTitle, Stat, formatDate, timeAgo, useNotify } from '../components/ui'

export default function Admin() {
  const qc = useQueryClient()
  const notify = useNotify()
  const [level, setLevel] = useState('')
  const [q, setQ] = useState('')
  const overview = useQuery({ queryKey: ['admin', 'overview'], queryFn: () => fetchData('/admin/overview') })
  const events = useQuery({ queryKey: ['admin', 'events', level], queryFn: () => fetchData(`/admin/events?level=${level}`), refetchInterval: 15_000 })
  const reports = useQuery({ queryKey: ['admin', 'reports'], queryFn: () => fetchData('/admin/reports') })
  const users = useQuery({ queryKey: ['admin', 'users', q], queryFn: () => fetchData(`/admin/users?q=${encodeURIComponent(q)}`) })
  const refresh = () => qc.invalidateQueries({ queryKey: ['admin'] })
  const resolve = useMutation({ mutationFn: (id) => api.post(`/admin/reports/${id}/resolve`), onSuccess: (r) => { notify.ok(r); refresh() }, onError: notify.err })
  const suspend = useMutation({ mutationFn: ({ id, action }) => api.post(`/admin/users/${id}/${action}`), onSuccess: (r) => { notify.ok(r); refresh() }, onError: notify.err })
  const levelColor = { ALERT: 'var(--bad)', WARNING: 'var(--warn)', INFO: 'var(--muted)' }

  return (
    <>
      <div className="page-head"><div><h1>Platform admin</h1><p className="muted">Security, reports and system health.</p></div></div>
      <Loader query={overview}>
        {(o) => (
          <div className="stats">
            <Stat n={o.users} label={`Users (${o.volunteers} volunteers)`} />
            <Stat n={o.organizations} label="Organizations" />
            <Stat n={o.forms} label="Forms" />
            <Stat n={o.applications} label="Applications" />
            <Stat n={o.open_reports} label="Open reports" />
            <Stat n={o.warnings} label="Warnings & alerts" />
          </div>
        )}
      </Loader>

      <SectionTitle right={
        <div className="segmented">
          {[['', 'All'], ['ALERT', 'Alerts'], ['WARNING', 'Warnings']].map(([v, l]) => (
            <button key={v} className={level === v ? 'on' : ''} onClick={() => setLevel(v)}>{l}</button>
          ))}
        </div>
      }>Monitoring events</SectionTitle>
      <Loader query={events}>
        {(rows) => rows.length === 0 ? <div className="card"><Empty title="Nothing to report" /></div> : (
          <div className="card flat table-wrap">
            <table>
              <thead><tr><th>When</th><th>Level</th><th>Event</th></tr></thead>
              <tbody>{rows.map((e) => (
                <tr key={e.id}>
                  <td className="small" style={{ whiteSpace: 'nowrap' }}>{timeAgo(e.created_at)}</td>
                  <td><b style={{ color: levelColor[e.level], fontSize: '.8rem' }}>{e.level}</b></td>
                  <td>{e.message}<br /><span className="small muted">{e.kind}{Object.keys(e.detail || {}).length ? ` · ${JSON.stringify(e.detail)}` : ''}</span></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </Loader>

      <SectionTitle>Reported issues</SectionTitle>
      <Loader query={reports}>
        {(rows) => rows.length === 0 ? <p className="muted">No open reports.</p> : (
          <div className="stack">{rows.map((r) => (
            <div className="card flat row between" key={r.id}>
              <div>
                <b>{r.target_type}{r.target_id ? ` #${r.target_id}` : ''}</b> <span className="small muted">by @{r.reporter.username} · {timeAgo(r.created_at)}</span>
                <p className="small" style={{ margin: '4px 0 0' }}>{r.reason}</p>
              </div>
              <button className="btn-sm" onClick={() => resolve.mutate(r.id)}>Mark resolved</button>
            </div>
          ))}</div>
        )}
      </Loader>

      <SectionTitle right={<input className="search" placeholder="Search users…" value={q} onChange={(e) => setQ(e.target.value)} />}>Users</SectionTitle>
      <Loader query={users}>
        {(rows) => (
          <div className="card flat table-wrap">
            <table>
              <thead><tr><th>User</th><th>Type</th><th>Verified</th><th>Joined</th><th></th></tr></thead>
              <tbody>{rows.map((u) => (
                <tr key={u.id}>
                  <td><b>{u.display_name}</b> <span className="small muted">@{u.username}</span>{u.is_platform_admin && <span className="tag on" style={{ marginLeft: 6 }}>admin</span>}</td>
                  <td className="small">{u.account_type}</td>
                  <td className="small">{u.is_verified ? '✓' : 'not yet'}</td>
                  <td className="small">{formatDate(u.created_at)}</td>
                  <td>{!u.is_platform_admin && (
                    <button className={`btn-sm ${u.is_suspended ? '' : 'btn-ghost btn-danger'}`}
                      onClick={() => suspend.mutate({ id: u.id, action: u.is_suspended ? 'unsuspend' : 'suspend' })}>
                      {u.is_suspended ? 'Unsuspend' : 'Suspend'}
                    </button>
                  )}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </Loader>
    </>
  )
}
