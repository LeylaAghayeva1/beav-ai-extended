import { useEffect, useState } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery } from '@tanstack/react-query'
import { api } from '../api'
import { homeFor, useAuth } from '../auth'
import { ErrorBox, Field, Spinner, useToast } from '../components/ui'

function safeNext(params) {
  const next = params.get('next')
  return next && next.startsWith('/') && !next.startsWith('//') ? next : null
}

export function Login() {
  const { signIn, user } = useAuth()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [form, setForm] = useState({ username: '', password: '' })
  const m = useMutation({
    mutationFn: () => api.post('/auth/login', form),
    onSuccess: (res) => {
      signIn(res.data.token, res.data.user)
      navigate(safeNext(params) || homeFor(res.data.user), { replace: true })
    },
  })
  if (user && !m.isSuccess) return <Navigate to={homeFor(user)} replace />
  return (
    <div className="card auth-card">
      <img className="mascot" src="/beav.png" alt="" />
      <h1 style={{ textAlign: 'center' }}>Welcome back</h1>
      <form onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
        <ErrorBox error={m.error} />
        <Field label="Username">
          <input autoComplete="username" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} required />
        </Field>
        <Field label="Password">
          <input type="password" autoComplete="current-password" value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })} required />
        </Field>
        <button className="btn-primary" style={{ width: '100%', justifyContent: 'center' }} disabled={m.isPending}>
          {m.isPending ? 'Logging in…' : 'Log in'}
        </button>
      </form>
      <p className="small muted" style={{ textAlign: 'center', marginTop: 14 }}>
        New here? <Link to={`/register${params.get('next') ? `?next=${encodeURIComponent(params.get('next'))}` : ''}`}>Create an account</Link>
      </p>
    </div>
  )
}

export function Register() {
  const { signIn } = useAuth()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [form, setForm] = useState({
    username: '', display_name: '', password: '',
    account_type: params.get('type') === 'organization' || params.get('next')?.startsWith('/invite') ? 'organization' : 'volunteer',
  })
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const m = useMutation({
    mutationFn: () => api.post('/auth/register', form),
    onSuccess: (res) => {
      signIn(res.data.token, res.data.user)
      const next = safeNext(params)
      navigate(`/verify${next ? `?next=${encodeURIComponent(next)}` : ''}`, { replace: true })
    },
  })
  return (
    <div className="card auth-card">
      <img className="mascot" src="/beav.png" alt="" />
      <h1 style={{ textAlign: 'center' }}>Join beav</h1>
      <form onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
        <ErrorBox error={m.error} />
        <Field label="I am">
          <div className="segmented" style={{ width: '100%' }}>
            {[['volunteer', 'A volunteer'], ['organization', 'An organization']].map(([v, l]) => (
              <button type="button" key={v} className={form.account_type === v ? 'on' : ''} style={{ flex: 1, justifyContent: 'center' }}
                onClick={() => setForm({ ...form, account_type: v })}>{l}</button>
            ))}
          </div>
        </Field>
        <Field label={form.account_type === 'organization' ? 'Your name or team name' : 'Your name'} hint="shown to others">
          <input value={form.display_name} onChange={set('display_name')} required minLength={2} />
        </Field>
        <Field label="Username" hint="letters, numbers, _ and .">
          <input autoComplete="username" value={form.username} onChange={set('username')} required minLength={3} pattern="[a-zA-Z0-9_.]+" />
        </Field>
        <Field label="Password" hint="at least 8 characters">
          <input type="password" autoComplete="new-password" value={form.password} onChange={set('password')} required minLength={8} />
        </Field>
        <p className="small muted">We don't ask for your email or phone. Next, you'll verify with Telegram.</p>
        <button className="btn-primary" style={{ width: '100%', justifyContent: 'center' }} disabled={m.isPending}>
          {m.isPending ? 'Creating…' : 'Create account'}
        </button>
      </form>
      <p className="small muted" style={{ textAlign: 'center', marginTop: 14 }}>
        Already have an account? <Link to="/login">Log in</Link>
      </p>
    </div>
  )
}

export function Verify() {
  const { user, loading, refresh } = useAuth()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const toast = useToast()
  const [tgId, setTgId] = useState('')
  const status = useQuery({
    queryKey: ['telegram-status'],
    queryFn: () => api.get('/auth/telegram').then((r) => r.data),
    enabled: !!user && !user.is_verified,
    refetchInterval: 4000,
  })
  const done = () => {
    refresh()
    toast('Your account is verified 🎉')
    navigate(safeNext(params) || homeFor({ ...user, is_verified: true }), { replace: true })
  }
  useEffect(() => { if (status.data?.verified) done() }, [status.data?.verified]) 
  const dev = useMutation({ mutationFn: () => api.post('/auth/telegram/dev-verify', { telegram_id: tgId }), onSuccess: done })

  if (loading) return <Spinner />
  if (!user) return <Navigate to="/login" replace />
  if (user.is_verified) return <Navigate to={homeFor(user)} replace />
  const v = status.data
  return (
    <div className="card auth-card" style={{ maxWidth: 480 }}>
      <img className="mascot" src="/beav.png" alt="" />
      <h1 style={{ textAlign: 'center' }}>Verify with Telegram</h1>
      <p className="muted" style={{ textAlign: 'center' }}>
        One quick step so every beav account belongs to a real person. Each Telegram account can be linked to only one beav account.
      </p>
      {!v ? <Spinner /> : (
        <div className="stack">
          <a className="btn btn-primary" style={{ width: '100%', justifyContent: 'center' }} href={v.bot_link} target="_blank" rel="noreferrer">
            Open @{v.bot_username} in Telegram
          </a>
          <p className="small muted" style={{ textAlign: 'center' }}>
            Press <b>Start</b> in the bot. If it asks for a code, send:
          </p>
          <div className="code">{v.code}</div>
          <p className="small muted" style={{ textAlign: 'center' }}>This page updates by itself once the bot confirms.</p>
          {v.dev_mode && (
            <div className="notice warn">
              <b>Development mode</b>
              <p className="small" style={{ margin: '4px 0 10px' }}>No bot running? Simulate the bot with any numeric Telegram ID.</p>
              <ErrorBox error={dev.error} />
              <form className="row" onSubmit={(e) => { e.preventDefault(); dev.mutate() }}>
                <input style={{ flex: 1 }} placeholder="e.g. 123456789" value={tgId} onChange={(e) => setTgId(e.target.value.replace(/\D/g, ''))} />
                <button disabled={!tgId || dev.isPending}>Simulate</button>
              </form>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
