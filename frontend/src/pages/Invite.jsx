import { Link, useNavigate, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, fetchData } from '../api'
import { useAuth } from '../auth'
import { Empty, ErrorBox, Spinner, formatDate, useNotify } from '../components/ui'

export default function Invite() {
  const { token } = useParams()
  const { user, loading } = useAuth()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const notify = useNotify()
  const query = useQuery({ queryKey: ['invite', token], queryFn: () => fetchData(`/invitations/${token}`), retry: false })
  const accept = useMutation({
    mutationFn: () => api.post(`/invitations/${token}/accept`),
    onSuccess: (r) => { notify.ok(r); qc.invalidateQueries({ queryKey: ['orgs'] }); navigate(`/org/${r.data.org_id}`) },
  })
  const decline = useMutation({
    mutationFn: () => api.post(`/invitations/${token}/decline`),
    onSuccess: (r) => { notify.ok(r); navigate('/') },
  })
  const next = encodeURIComponent(`/invite/${token}`)

  if (query.isLoading || loading) return <Spinner />
  if (query.error) return <div className="card auth-card"><Empty title="Invitation not available">{query.error.message}</Empty></div>
  const inv = query.data
  return (
    <div className="card auth-card" style={{ maxWidth: 480, textAlign: 'center' }}>
      <img className="mascot" src="/beav.png" alt="" />
      <p className="muted small">You're invited to join</p>
      <h1>{inv.organization.name}</h1>
      <p>as <span className="tag on">{inv.role}</span></p>
      {inv.organization.description && <p className="muted small">{inv.organization.description}</p>}
      <p className="small muted">Valid until {formatDate(inv.expires_at)}</p>
      <ErrorBox error={accept.error || decline.error} />
      {!user ? (
        <div className="stack">
          <p className="small">Log in or create an <b>organization</b> account to accept. You'll verify with Telegram first.</p>
          <div className="row" style={{ justifyContent: 'center' }}>
            <Link className="btn btn-primary" to={`/register?type=organization&next=${next}`}>Create account</Link>
            <Link className="btn" to={`/login?next=${next}`}>Log in</Link>
          </div>
        </div>
      ) : !user.is_verified ? (
        <Link className="btn btn-primary" to={`/verify?next=${next}`}>Verify with Telegram first</Link>
      ) : (
        <div className="row" style={{ justifyContent: 'center' }}>
          <button className="btn-primary" disabled={accept.isPending} onClick={() => accept.mutate()}>Accept</button>
          <button disabled={decline.isPending} onClick={() => decline.mutate()}>Decline</button>
        </div>
      )}
      <p className="small muted" style={{ marginTop: 16 }}>
        Prefer Telegram? <a href={inv.telegram_link} target="_blank" rel="noreferrer">Open the invitation in our bot</a>.
      </p>
    </div>
  )
}
