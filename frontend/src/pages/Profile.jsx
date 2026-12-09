import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api, setToken } from '../api'
import { useAuth } from '../auth'
import { ErrorBox, Field, SectionTitle, useNotify } from '../components/ui'

function TagInput({ value, onChange, placeholder }) {
  const [draft, setDraft] = useState('')
  const add = () => {
    const t = draft.trim().toLowerCase()
    if (t && !value.includes(t) && value.length < 12) onChange([...value, t])
    setDraft('')
  }
  return (
    <div>
      <div style={{ marginBottom: 6 }}>
        {value.map((t) => (
          <button type="button" key={t} className="tag on" onClick={() => onChange(value.filter((x) => x !== t))} title="Remove">{t} ✕</button>
        ))}
      </div>
      <input value={draft} placeholder={placeholder} onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); add() } }} onBlur={add} />
    </div>
  )
}

export default function Profile() {
  const { user, refresh } = useAuth()
  const qc = useQueryClient()
  const notify = useNotify()
  const navigate = useNavigate()
  const [p, setP] = useState({ display_name: user.display_name, bio: user.bio, city: user.city, interests: user.interests, skills: user.skills })
  const [pw, setPw] = useState({ current_password: '', new_password: '' })
  const save = useMutation({
    mutationFn: () => api.patch('/me', p),
    onSuccess: (r) => { notify.ok(r); refresh(); qc.invalidateQueries({ queryKey: ['recommendations'] }) },
  })
  const changePw = useMutation({
    mutationFn: () => api.post('/me/password', pw),
    onSuccess: (r) => { notify.ok(r); setPw({ current_password: '', new_password: '' }) },
  })
  const remove = useMutation({
    mutationFn: () => api.del('/me'),
    onSuccess: () => { setToken(null); qc.setQueryData(['me'], null); qc.removeQueries({ predicate: (q) => q.queryKey[0] !== 'me' }); navigate('/') },
    onError: notify.err,
  })
  const set = (k) => (e) => setP({ ...p, [k]: e.target.value })

  return (
    <div className="narrow">
      <div className="page-head">
        <div>
          <h1>Your profile</h1>
          <p className="muted small">@{user.username} · {user.account_type} · Telegram {user.telegram_username ? `@${user.telegram_username}` : 'linked'} ✓</p>
        </div>
      </div>
      <form className="card" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
        <ErrorBox error={save.error} />
        <Field label="Name"><input value={p.display_name} onChange={set('display_name')} /></Field>
        <Field label="City" hint="optional"><input value={p.city} onChange={set('city')} /></Field>
        <Field label="About you" hint="optional"><textarea value={p.bio} onChange={set('bio')} maxLength={600} /></Field>
        {user.account_type === 'volunteer' && (
          <>
            <Field label="Interests" hint="press Enter after each, used for recommendations">
              <TagInput value={p.interests} onChange={(v) => setP({ ...p, interests: v })} placeholder="environment, animals, education…" />
            </Field>
            <Field label="Skills" hint="press Enter after each">
              <TagInput value={p.skills} onChange={(v) => setP({ ...p, skills: v })} placeholder="first aid, english, photography…" />
            </Field>
          </>
        )}
        <button className="btn-primary" disabled={save.isPending}>Save profile</button>
      </form>

      <SectionTitle>Password</SectionTitle>
      <form className="card" onSubmit={(e) => { e.preventDefault(); changePw.mutate() }}>
        <ErrorBox error={changePw.error} />
        <Field label="Current password"><input type="password" autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} required /></Field>
        <Field label="New password" hint="at least 8 characters"><input type="password" autoComplete="new-password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} required minLength={8} /></Field>
        <button disabled={changePw.isPending}>Change password</button>
      </form>

      <SectionTitle>Your data</SectionTitle>
      <div className="card flat">
        <p className="small muted">We keep only what beav needs: your name, username, optional profile details and your Telegram link. Deleting your account removes your applications and messages too.</p>
        <button className="btn-danger" onClick={() => confirm('Delete your account forever? This cannot be undone.') && remove.mutate()}>Delete my account</button>
      </div>
    </div>
  )
}
