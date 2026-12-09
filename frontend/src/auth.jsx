import { createContext, useContext, useEffect } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api, getToken, setToken } from './api'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const qc = useQueryClient()
  const me = useQuery({
    queryKey: ['me'],
    queryFn: () => (getToken() ? api.get('/auth/me').then((r) => r.data) : null),
    staleTime: 60_000,
    retry: false,
  })

  useEffect(() => {
    const onLogout = () => {
      qc.setQueryData(['me'], null)
      qc.removeQueries({ predicate: (q) => q.queryKey[0] !== 'me' })
    }
    window.addEventListener('beav:logout', onLogout)
    return () => window.removeEventListener('beav:logout', onLogout)
  }, [qc])

  const value = {
    user: me.data || null,
    loading: me.isLoading,
    signIn(token, user) {
      setToken(token)
      qc.setQueryData(['me'], user)
      qc.removeQueries({ predicate: (q) => q.queryKey[0] !== 'me' })
    },
    async signOut() {
      try { await api.post('/auth/logout') } catch { /* already gone */ }
      setToken(null)
      qc.setQueryData(['me'], null)
      qc.removeQueries({ predicate: (q) => q.queryKey[0] !== 'me' })
    },
    refresh: () => qc.invalidateQueries({ queryKey: ['me'] }),
  }
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export const useAuth = () => useContext(AuthContext)

export function homeFor(user) {
  if (!user) return '/'
  if (!user.is_verified && !user.is_platform_admin) return '/verify'
  return user.account_type === 'volunteer' ? '/discover' : '/org'
}
