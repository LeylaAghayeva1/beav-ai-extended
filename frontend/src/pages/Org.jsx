import { useState } from 'react'
import { Link, NavLink, Outlet, useNavigate, useOutletContext, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, fetchData } from '../api'
import { useAuth } from '../auth'
import { BarList, Columns } from '../components/charts'
import { Empty, ErrorBox, Field, Loader, SectionTitle, Stat, Status, Tags, formatDate, useNotify, useToast } from '../components/ui'

const can = (org, p) => org.permissions.includes(p)


export function OrgHome() {
  const { user } = useAuth()
  const qc = useQueryClient()
  const navigate = useNavigate()
  const [form, setForm] = useState({ name: '', description: '' })
  const orgs = useQuery({ queryKey: ['orgs'], queryFn: () => fetchData('/organizations') })
  const create = useMutation({
    mutationFn: () => api.post('/organizations', form),
    onSuccess: (r) => { qc.invalidateQueries({ queryKey: ['orgs'] }); navigate(`/org/${r.data.id}`) },
  })
  return (
    <>
      <div className="page-head">
        <div><h1>Your organizations</h1><p className="muted">Hi {user.display_name}. Pick a workspace or start a new one.</p></div>
      </div>
      <div className="grid-2">
        <Loader query={orgs}>
          {(rows) => rows.length === 0 ? (
            <div className="card"><Empty title="No organizations yet">Create one, or open an invitation link from your team.</Empty></div>
          ) : (
            <div className="grid" style={{ alignContent: 'start' }}>
              {rows.map((o) => (
                <Link key={o.id} to={`/org/${o.id}`} className="card link">
                  <h3>{o.name}</h3>
                  <div className="card-meta"><span className="tag on">{o.my_role}</span><span>👥 {o.members} member{o.members === 1 ? '' : 's'}</span></div>
                  {o.description && <p className="small muted" style={{ margin: 0 }}>{o.description}</p>}
                </Link>
              ))}
            </div>
          )}
        </Loader>
        <form className="card" style={{ alignSelf: 'start' }} onSubmit={(e) => { e.preventDefault(); create.mutate() }}>
          <h2>New organization</h2>
          <ErrorBox error={create.error} />
          <Field label="Name"><input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required minLength={2} /></Field>
          <Field label="What do you do?" hint="optional"><textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
          <button className="btn-primary" disabled={create.isPending}>Create</button>
        </form>
      </div>
    </>
  )
}


export function OrgShell() {
  const { orgId } = useParams()
  const query = useQuery({ queryKey: ['org', orgId], queryFn: () => fetchData(`/organizations/${orgId}`) })
  return (
    <Loader query={query}>
      {(org) => (
        <>
          <div className="page-head">
            <div>
              <Link to="/org" className="small">← All organizations</Link>
              <h1 style={{ marginTop: 4 }}>{org.name}</h1>
              <p className="muted small">You are <b>{org.my_role}</b> · {org.members} member{org.members === 1 ? '' : 's'}</p>
            </div>
          </div>
          <nav className="tabs">
            <NavLink end to={`/org/${org.id}`}>Overview</NavLink>
            <NavLink to={`/org/${org.id}/forms`}>Forms</NavLink>
            <NavLink to={`/org/${org.id}/groups`}>Groups</NavLink>
            <NavLink to={`/org/${org.id}/members`}>Members</NavLink>
          </nav>
          <Outlet context={{ org }} />
        </>
      )}
    </Loader>
  )
}


export function OrgOverview() {
  const { org } = useOutletContext()
  const query = useQuery({ queryKey: ['analytics', org.id], queryFn: () => fetchData(`/organizations/${org.id}/analytics`) })
  const label = { pending: 'In review', accepted: 'Accepted', waitlisted: 'Waitlisted', rejected: 'Not accepted', withdrawn: 'Withdrawn' }
  return (
    <Loader query={query}>
      {(a) => (
        <>
          <div className="stats">
            <Stat n={a.totals.applications} label="Applications" />
            <Stat n={a.totals.unique_volunteers} label="Volunteers" />
            <Stat n={a.totals.acceptance_rate != null ? `${a.totals.acceptance_rate}%` : '–'} label="Acceptance rate" />
            <Stat n={`${a.totals.published_forms}/${a.totals.forms}`} label="Open forms" />
            <Stat n={a.totals.group_members} label="Group members" />
          </div>

          <div className="grid-2" style={{ marginTop: 16 }}>
            <div className="card">
              <h3>Applications, last 30 days</h3>
              <p className="small muted">Hover a column to see the day.</p>
              <Columns points={a.applications_per_day} />
            </div>
            <div className="card">
              <h3>By status</h3>
              <BarList items={Object.entries(a.applications_by_status).map(([k, v]) => ({ label: label[k] || k, count: v }))} />
            </div>
          </div>

          <SectionTitle>Forms</SectionTitle>
          {a.per_form.length === 0 ? <p className="muted">No forms yet.</p> : (
            <div className="card flat table-wrap">
              <table>
                <thead><tr><th>Form</th><th>Status</th><th>Applications</th><th>Accepted</th><th>Filled</th></tr></thead>
                <tbody>{a.per_form.map((f) => (
                  <tr key={f.id}>
                    <td><Link to={`/org/${org.id}/forms/${f.id}`}>{f.title}</Link></td>
                    <td><Status value={f.status} /></td>
                    <td>{f.applications}</td>
                    <td>{f.accepted}{f.capacity ? ` / ${f.capacity}` : ''}</td>
                    <td>{f.fill_rate != null ? `${f.fill_rate}%` : '–'}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          )}

          <div className="grid" style={{ marginTop: 16 }}>
            <div className="card"><h3>Common interests</h3><p className="small muted">Shown when 2+ applicants share it.</p><BarList items={a.top_interests} empty="Not enough data yet." /></div>
            <div className="card"><h3>Common skills</h3><p className="small muted">Shown when 2+ applicants share it.</p><BarList items={a.top_skills} empty="Not enough data yet." /></div>
            <div className="card"><h3>Group members</h3><BarList items={a.groups.map((g) => ({ label: g.name, count: g.members }))} empty="No groups yet." /></div>
          </div>
        </>
      )}
    </Loader>
  )
}


export function OrgForms() {
  const { org } = useOutletContext()
  const qc = useQueryClient()
  const notify = useNotify()
  const query = useQuery({ queryKey: ['org-forms', org.id], queryFn: () => fetchData(`/organizations/${org.id}/forms`) })
  const act = useMutation({
    mutationFn: ({ id, action }) => action === 'delete' ? api.del(`/forms/${id}`) : api.post(`/forms/${id}/${action}`),
    onSuccess: (r) => { notify.ok(r); qc.invalidateQueries({ queryKey: ['org-forms', org.id] }); qc.invalidateQueries({ queryKey: ['analytics', org.id] }) },
    onError: notify.err,
  })
  const manage = can(org, 'manage_forms')
  return (
    <>
      <div className="row between" style={{ marginBottom: 16 }}>
        <p className="muted" style={{ margin: 0 }}>Draft → publish → close. Applicants get notified when a form changes.</p>
        {manage && <Link to={`/org/${org.id}/forms/new`} className="btn btn-primary">+ New form</Link>}
      </div>
      <Loader query={query}>
        {(rows) => rows.length === 0 ? <div className="card"><Empty title="No forms yet">Create your first registration form.</Empty></div> : (
          <div className="card flat table-wrap">
            <table>
              <thead><tr><th>Form</th><th>Status</th><th>Date</th><th>Applications</th><th></th></tr></thead>
              <tbody>{rows.map((f) => (
                <tr key={f.id}>
                  <td><Link to={`/org/${org.id}/forms/${f.id}`}><b>{f.title}</b></Link><br /><Tags tags={f.tags} /></td>
                  <td><Status value={f.status} /></td>
                  <td className="small">{formatDate(f.event_date) || '–'}</td>
                  <td>{f.submissions}{f.capacity ? <span className="muted small"> · {f.taken}/{f.capacity} spots</span> : ''}</td>
                  <td>
                    <div className="row" style={{ justifyContent: 'flex-end' }}>
                      {manage && f.status !== 'closed' && <Link to={`/org/${org.id}/forms/${f.id}/edit`} className="btn btn-sm btn-ghost">Edit</Link>}
                      {manage && f.status !== 'published' && <button className="btn-sm" onClick={() => act.mutate({ id: f.id, action: 'publish' })}>{f.status === 'closed' ? 'Reopen' : 'Publish'}</button>}
                      {manage && f.status === 'published' && <button className="btn-sm" onClick={() => confirm('Close registration?') && act.mutate({ id: f.id, action: 'close' })}>Close</button>}
                      {manage && f.status === 'draft' && f.submissions === 0 && <button className="btn-sm btn-ghost btn-danger" onClick={() => confirm('Delete this draft?') && act.mutate({ id: f.id, action: 'delete' })}>Delete</button>}
                    </div>
                  </td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </Loader>
    </>
  )
}


function GroupForm({ org, initial, onDone }) {
  const notify = useNotify()
  const [g, setG] = useState(initial || { name: '', description: '', tags: [] })
  const [tags, setTags] = useState((initial?.tags || []).join(', '))
  const m = useMutation({
    mutationFn: () => {
      const body = { name: g.name, description: g.description, tags: tags.split(',').map((t) => t.trim()).filter(Boolean) }
      return initial ? api.put(`/groups/${initial.id}`, body) : api.post(`/organizations/${org.id}/groups`, body)
    },
    onSuccess: (r) => { notify.ok(r); onDone() },
  })
  return (
    <form className="card" onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
      <h3>{initial ? 'Edit group' : 'New group'}</h3>
      <ErrorBox error={m.error} />
      <Field label="Name"><input value={g.name} onChange={(e) => setG({ ...g, name: e.target.value })} required minLength={2} /></Field>
      <Field label="Description"><textarea value={g.description} onChange={(e) => setG({ ...g, description: e.target.value })} /></Field>
      <Field label="Tags" hint="comma separated"><input value={tags} onChange={(e) => setTags(e.target.value)} placeholder="environment, outdoors" /></Field>
      <div className="row">
        <button className="btn-primary" disabled={m.isPending}>Save</button>
        <button type="button" className="btn-ghost" onClick={onDone}>Cancel</button>
      </div>
    </form>
  )
}

export function OrgGroups() {
  const { org } = useOutletContext()
  const qc = useQueryClient()
  const notify = useNotify()
  const [editing, setEditing] = useState(null)
  const query = useQuery({ queryKey: ['org-groups', org.id], queryFn: () => fetchData(`/organizations/${org.id}/groups`) })
  const refresh = () => { setEditing(null); qc.invalidateQueries({ queryKey: ['org-groups', org.id] }); qc.invalidateQueries({ queryKey: ['groups'] }) }
  const del = useMutation({ mutationFn: (id) => api.del(`/groups/${id}`), onSuccess: (r) => { notify.ok(r); refresh() }, onError: notify.err })
  const manage = can(org, 'manage_groups')
  return (
    <>
      <div className="row between" style={{ marginBottom: 16 }}>
        <p className="muted" style={{ margin: 0 }}>Volunteers can discover, join and chat in your groups.</p>
        {manage && !editing && <button className="btn-primary" onClick={() => setEditing('new')}>+ New group</button>}
      </div>
      {editing && <div style={{ marginBottom: 16 }}><GroupForm org={org} initial={editing === 'new' ? null : editing} onDone={refresh} /></div>}
      <Loader query={query}>
        {(rows) => rows.length === 0 ? <div className="card"><Empty title="No groups yet" /></div> : (
          <div className="grid">
            {rows.map((g) => (
              <div className="card" key={g.id}>
                <h3><Link to={`/groups/${g.id}`}>{g.name}</Link></h3>
                <p className="small muted">👥 {g.members} members</p>
                {g.description && <p className="small">{g.description}</p>}
                <Tags tags={g.tags} />
                {manage && (
                  <div className="row" style={{ marginTop: 10 }}>
                    <button className="btn-sm" onClick={() => setEditing(g)}>Edit</button>
                    <button className="btn-sm btn-ghost btn-danger" onClick={() => confirm(`Delete "${g.name}" and its messages?`) && del.mutate(g.id)}>Delete</button>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </Loader>
    </>
  )
}


export function OrgMembers() {
  const { org } = useOutletContext()
  const { user } = useAuth()
  const qc = useQueryClient()
  const notify = useNotify()
  const toast = useToast()
  const navigate = useNavigate()
  const [role, setRole] = useState('manager')
  const [settings, setSettings] = useState({ name: org.name, description: org.description })
  const owner = can(org, 'invite')
  const members = useQuery({ queryKey: ['members', org.id], queryFn: () => fetchData(`/organizations/${org.id}/members`) })
  const invites = useQuery({ queryKey: ['invites', org.id], queryFn: () => fetchData(`/organizations/${org.id}/invitations`), enabled: owner })
  const refresh = () => { qc.invalidateQueries({ queryKey: ['members', org.id] }); qc.invalidateQueries({ queryKey: ['invites', org.id] }); qc.invalidateQueries({ queryKey: ['org', String(org.id)] }) }
  const opts = { onSuccess: (r) => { notify.ok(r); refresh() }, onError: notify.err }
  const invite = useMutation({ mutationFn: () => api.post(`/organizations/${org.id}/invitations`, { role }), ...opts })
  const revoke = useMutation({ mutationFn: (id) => api.del(`/organizations/${org.id}/invitations/${id}`), ...opts })
  const changeRole = useMutation({ mutationFn: ({ id, role }) => api.patch(`/organizations/${org.id}/members/${id}`, { role }), ...opts })
  const removeM = useMutation({
    mutationFn: (m) => api.del(`/organizations/${org.id}/members/${m.membership_id}`),
    onSuccess: (r, m) => { notify.ok(r); if (m.id === user.id) { qc.invalidateQueries({ queryKey: ['orgs'] }); navigate('/org') } else refresh() },
    onError: notify.err,
  })
  const save = useMutation({ mutationFn: () => api.put(`/organizations/${org.id}`, settings), ...opts })
  const delOrg = useMutation({
    mutationFn: () => api.del(`/organizations/${org.id}`),
    onSuccess: (r) => { notify.ok(r); qc.invalidateQueries({ queryKey: ['orgs'] }); navigate('/org') }, onError: notify.err,
  })
  const copy = async (text) => { try { await navigator.clipboard.writeText(text); toast('Link copied') } catch { prompt('Copy this link:', text) } }

  return (
    <div className="grid-2">
      <div>
        <h2>Members</h2>
        <Loader query={members}>
          {(rows) => (
            <div className="card flat table-wrap">
              <table>
                <thead><tr><th>Name</th><th>Role</th><th>Joined</th><th></th></tr></thead>
                <tbody>{rows.map((m) => (
                  <tr key={m.membership_id}>
                    <td><b>{m.display_name}</b><br /><span className="small muted">@{m.username}</span></td>
                    <td>
                      {owner && m.role !== 'owner' ? (
                        <select value={m.role} onChange={(e) => changeRole.mutate({ id: m.membership_id, role: e.target.value })} style={{ width: 'auto' }}>
                          <option value="manager">manager</option><option value="reviewer">reviewer</option>
                        </select>
                      ) : <span className="tag on">{m.role}</span>}
                    </td>
                    <td className="small">{formatDate(m.joined_at)}</td>
                    <td>{m.role !== 'owner' && (owner || m.id === user.id) && (
                      <button className="btn-sm btn-ghost btn-danger" onClick={() => confirm(m.id === user.id ? 'Leave this organization?' : `Remove ${m.display_name}?`) && removeM.mutate(m)}>
                        {m.id === user.id ? 'Leave' : 'Remove'}
                      </button>
                    )}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          )}
        </Loader>
        <div className="card flat" style={{ marginTop: 16 }}>
          <h3>What each role can do</h3>
          <p className="small" style={{ margin: 0 }}><b>owner</b>: everything, including invitations and settings<br />
            <b>manager</b>: create and edit forms and groups, review applications, see analytics<br />
            <b>reviewer</b>: review applications and see analytics</p>
        </div>
      </div>

      {owner && (
        <aside className="stack">
          <div className="card">
            <h3>Invite a teammate</h3>
            <p className="small muted">Create a link and send it to them. They accept on the website or in our Telegram bot. Links expire after 7 days.</p>
            <div className="row">
              <select value={role} onChange={(e) => setRole(e.target.value)} style={{ flex: 1 }}>
                <option value="manager">as manager</option><option value="reviewer">as reviewer</option>
              </select>
              <button className="btn-primary" disabled={invite.isPending} onClick={() => invite.mutate()}>Create link</button>
            </div>
            <Loader query={invites}>
              {(rows) => rows.length > 0 && (
                <div style={{ marginTop: 14 }} className="stack">
                  {rows.map((i) => (
                    <div key={i.id} className="small" style={{ borderTop: '1px solid var(--line)', paddingTop: 10 }}>
                      <div className="row between"><span><b>{i.role}</b> · {i.status}</span><span className="muted">until {formatDate(i.expires_at)}</span></div>
                      {i.status === 'pending' && (
                        <div className="row" style={{ marginTop: 6 }}>
                          <button className="btn-sm" onClick={() => copy(i.link)}>Copy web link</button>
                          <button className="btn-sm" onClick={() => copy(i.telegram_link)}>Copy Telegram link</button>
                          <button className="btn-sm btn-ghost btn-danger" onClick={() => revoke.mutate(i.id)}>Revoke</button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </Loader>
          </div>
          <form className="card" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
            <h3>Settings</h3>
            <Field label="Name"><input value={settings.name} onChange={(e) => setSettings({ ...settings, name: e.target.value })} /></Field>
            <Field label="Description"><textarea value={settings.description} onChange={(e) => setSettings({ ...settings, description: e.target.value })} /></Field>
            <div className="row between">
              <button disabled={save.isPending}>Save</button>
              <button type="button" className="btn-ghost btn-danger btn-sm"
                onClick={() => confirm(`Delete ${org.name} with all its forms, applications and groups?`) && delOrg.mutate()}>Delete organization</button>
            </div>
          </form>
        </aside>
      )}
    </div>
  )
}
