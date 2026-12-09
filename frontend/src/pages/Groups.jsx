import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, fetchData } from '../api'
import { useAuth } from '../auth'
import { Empty, Loader, Tags, timeAgo, useNotify } from '../components/ui'
import { GroupCard } from './Discover'

export function Groups() {
  const [tab, setTab] = useState('all')
  const [q, setQ] = useState('')
  const query = useQuery({
    queryKey: ['groups', tab, q],
    queryFn: () => fetchData(`/groups?joined=${tab === 'mine'}&q=${encodeURIComponent(q)}`),
    placeholderData: keepPreviousData,
  })
  return (
    <>
      <div className="page-head">
        <div><h1>Community groups</h1><p className="muted">Meet people who care about the same things.</p></div>
        <div className="segmented">
          <button className={tab === 'all' ? 'on' : ''} onClick={() => setTab('all')}>Discover</button>
          <button className={tab === 'mine' ? 'on' : ''} onClick={() => setTab('mine')}>Joined</button>
        </div>
      </div>
      <input className="search" placeholder="Search groups…" value={q} onChange={(e) => setQ(e.target.value)} style={{ marginBottom: 16 }} />
      <Loader query={query}>
        {(rows) => rows.length === 0
          ? <Empty title={tab === 'mine' ? "You haven't joined a group yet" : 'No groups found'} />
          : <div className="grid">{rows.map((g) => <GroupCard key={g.id} g={g} />)}</div>}
      </Loader>
    </>
  )
}

function Chat({ group }) {
  const { user } = useAuth()
  const notify = useNotify()
  const qc = useQueryClient()
  const [body, setBody] = useState('')
  const listRef = useRef(null)
  const msgs = useQuery({
    queryKey: ['messages', group.id],
    queryFn: () => fetchData(`/groups/${group.id}/messages`),
    refetchInterval: 5000, // simple polling keeps the chat fresh
  })
  const send = useMutation({
    mutationFn: () => api.post(`/groups/${group.id}/messages`, { body }),
    onSuccess: () => { setBody(''); qc.invalidateQueries({ queryKey: ['messages', group.id] }) },
    onError: notify.err,
  })
  const report = useMutation({
    mutationFn: (m) => api.post('/reports', { target_type: 'message', target_id: m.id, reason: `Reported message in ${group.name}: "${m.body.slice(0, 120)}"` }),
    onSuccess: notify.ok, onError: notify.err,
  })
  useEffect(() => { listRef.current?.scrollTo(0, listRef.current.scrollHeight) }, [msgs.data?.length])

  return (
    <div className="card chat">
      <div className="chat-list" ref={listRef}>
        {msgs.data?.length === 0 && <p className="muted small" style={{ margin: 'auto' }}>No messages yet. Say hi 👋</p>}
        {msgs.data?.map((m) => {
          const me = m.author.id === user.id
          return (
            <div key={m.id} className={`msg ${me ? 'me' : ''}`}>
              <div className="who">
                <b>{me ? 'You' : m.author.display_name}</b><span>{timeAgo(m.created_at)}</span>
                {!me && <button className="btn-ghost btn-sm" style={{ padding: '0 4px', fontSize: '.7rem' }}
                  onClick={() => confirm('Report this message to the beav team?') && report.mutate(m)}>report</button>}
              </div>
              <div className="bubble">{m.body}</div>
            </div>
          )
        })}
      </div>
      <form className="chat-form" onSubmit={(e) => { e.preventDefault(); if (body.trim()) send.mutate() }}>
        <input placeholder="Write a message…" value={body} onChange={(e) => setBody(e.target.value)} maxLength={2000} />
        <button className="btn-primary" disabled={!body.trim() || send.isPending}>Send</button>
      </form>
    </div>
  )
}

export function GroupDetail() {
  const { id } = useParams()
  const qc = useQueryClient()
  const notify = useNotify()
  const query = useQuery({ queryKey: ['group', id], queryFn: () => fetchData(`/groups/${id}`) })
  const toggle = useMutation({
    mutationFn: (joined) => api.post(`/groups/${id}/${joined ? 'leave' : 'join'}`),
    onSuccess: (r) => { notify.ok(r); qc.invalidateQueries({ queryKey: ['group', id] }); qc.invalidateQueries({ queryKey: ['groups'] }); qc.invalidateQueries({ queryKey: ['my-groups'] }) },
    onError: notify.err,
  })
  return (
    <Loader query={query}>
      {(g) => (
        <div className="grid-2">
          <div>
            {g.can_chat ? <Chat group={g} /> : (
              <div className="card"><Empty title="Join to see the conversation">Only members can read and write messages.</Empty></div>
            )}
          </div>
          <aside className="card" style={{ alignSelf: 'start' }}>
            <span className="small muted">{g.org_name}</span>
            <h1 style={{ fontSize: '1.4rem' }}>{g.name}</h1>
            <p className="muted small">👥 {g.members} member{g.members === 1 ? '' : 's'}</p>
            {g.description && <p>{g.description}</p>}
            <Tags tags={g.tags} />
            <div className="row" style={{ marginTop: 12 }}>
              {!g.can_manage || g.joined ? (
                <button className={g.joined ? 'btn-sm' : 'btn-primary'} disabled={toggle.isPending} onClick={() => toggle.mutate(g.joined)}>
                  {g.joined ? 'Leave group' : 'Join group'}
                </button>
              ) : null}
              {g.can_manage && <Link className="btn btn-sm" to={`/org/${g.org_id}/groups`}>Manage</Link>}
            </div>
          </aside>
        </div>
      )}
    </Loader>
  )
}
