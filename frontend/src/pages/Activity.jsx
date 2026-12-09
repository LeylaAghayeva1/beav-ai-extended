import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { fetchData } from '../api'
import { Empty, Loader, SectionTitle, Stat, Status, formatDate } from '../components/ui'
import { GroupCard } from './Discover'

// FR-10: submitted forms, joined groups and participation history
export default function Activity() {
  const history = useQuery({ queryKey: ['history'], queryFn: () => fetchData('/me/history') })
  const subs = useQuery({ queryKey: ['my-submissions'], queryFn: () => fetchData('/me/submissions') })
  const groups = useQuery({ queryKey: ['my-groups'], queryFn: () => fetchData('/me/groups') })

  return (
    <>
      <div className="page-head"><div><h1>My activity</h1><p className="muted">Everything you applied to, joined and took part in.</p></div></div>
      <Loader query={history}>
        {(h) => (
          <>
            <div className="stats">
              <Stat n={h.stats.applications} label="Applications" />
              <Stat n={h.stats.accepted} label="Accepted" />
              <Stat n={h.stats.events_attended} label="Events done" />
              <Stat n={h.stats.groups} label="Groups" />
            </div>
            <SectionTitle>Upcoming</SectionTitle>
            {h.upcoming.length === 0 ? <p className="muted">No upcoming events yet. <Link to="/discover">Find one</Link>.</p> : (
              <div className="grid">
                {h.upcoming.map((s) => (
                  <Link key={s.id} to={`/forms/${s.form_id}`} className="card link">
                    <h3>{s.form.title}</h3>
                    <div className="card-meta"><span>📅 {formatDate(s.form.event_date) || 'Date TBA'}</span><span>📍 {s.form.location}</span></div>
                    <span className="small muted">{s.form.org_name}</span>
                  </Link>
                ))}
              </div>
            )}
            {h.past.length > 0 && (
              <>
                <SectionTitle>Participation history</SectionTitle>
                <div className="card flat table-wrap">
                  <table>
                    <thead><tr><th>Event</th><th>Organization</th><th>Date</th></tr></thead>
                    <tbody>{h.past.map((s) => (
                      <tr key={s.id}><td><Link to={`/forms/${s.form_id}`}>{s.form.title}</Link></td><td>{s.form.org_name}</td><td>{formatDate(s.form.event_date)}</td></tr>
                    ))}</tbody>
                  </table>
                </div>
              </>
            )}
          </>
        )}
      </Loader>

      <SectionTitle>All applications</SectionTitle>
      <Loader query={subs}>
        {(rows) => rows.length === 0 ? <Empty title="No applications yet"><Link to="/discover">Browse opportunities</Link></Empty> : (
          <div className="card flat table-wrap">
            <table>
              <thead><tr><th>Form</th><th>Organization</th><th>Applied</th><th>Status</th></tr></thead>
              <tbody>{rows.map((s) => (
                <tr key={s.id}>
                  <td><Link to={`/forms/${s.form_id}`}>{s.form.title}</Link></td>
                  <td>{s.form.org_name}</td>
                  <td>{formatDate(s.created_at)}</td>
                  <td><Status value={s.status} /></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </Loader>

      <SectionTitle>My groups</SectionTitle>
      <Loader query={groups}>
        {(rows) => rows.length === 0 ? <p className="muted">You haven't joined a group yet. <Link to="/groups">Discover groups</Link>.</p> : (
          <div className="grid">{rows.map((g) => <GroupCard key={g.id} g={g} />)}</div>
        )}
      </Loader>
    </>
  )
}
