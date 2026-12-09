import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import './styles.css'
import { AuthProvider, homeFor, useAuth } from './auth'
import { Spinner, ToastProvider } from './components/ui'
import Layout from './components/Layout'
import Landing from './pages/Landing'
import { Login, Register, Verify } from './pages/Auth'
import Discover from './pages/Discover'
import FormDetail from './pages/FormDetail'
import Activity from './pages/Activity'
import { GroupDetail, Groups } from './pages/Groups'
import Profile from './pages/Profile'
import Notifications from './pages/Notifications'
import { OrgHome, OrgShell, OrgOverview, OrgForms, OrgGroups, OrgMembers } from './pages/Org'
import { FormEditor, FormReview } from './pages/OrgForm'
import Invite from './pages/Invite'
import Admin from './pages/Admin'

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 15_000, retry: 1, refetchOnWindowFocus: false } },
})

function Private({ children, type }) {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) return <Spinner />
  if (!user) return <Navigate to={`/login?next=${encodeURIComponent(location.pathname)}`} replace />
  if (!user.is_verified && !user.is_platform_admin) return <Navigate to="/verify" replace />
  if (type && user.account_type !== type && !user.is_platform_admin) return <Navigate to={homeFor(user)} replace />
  return children
}

function Home() {
  const { user, loading } = useAuth()
  if (loading) return <Spinner />
  return user ? <Navigate to={homeFor(user)} replace /> : <Landing />
}

function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        <Route path="login" element={<Login />} />
        <Route path="register" element={<Register />} />
        <Route path="verify" element={<Verify />} />
        <Route path="invite/:token" element={<Invite />} />

        <Route path="discover" element={<Private type="volunteer"><Discover /></Private>} />
        <Route path="activity" element={<Private type="volunteer"><Activity /></Private>} />
        <Route path="forms/:id" element={<Private><FormDetail /></Private>} />
        <Route path="groups" element={<Private><Groups /></Private>} />
        <Route path="groups/:id" element={<Private><GroupDetail /></Private>} />
        <Route path="profile" element={<Private><Profile /></Private>} />
        <Route path="notifications" element={<Private><Notifications /></Private>} />
        <Route path="admin" element={<Private><Admin /></Private>} />

        <Route path="org" element={<Private type="organization"><OrgHome /></Private>} />
        <Route path="org/:orgId" element={<Private type="organization"><OrgShell /></Private>}>
          <Route index element={<OrgOverview />} />
          <Route path="forms" element={<OrgForms />} />
          <Route path="forms/new" element={<FormEditor />} />
          <Route path="forms/:formId" element={<FormReview />} />
          <Route path="forms/:formId/edit" element={<FormEditor />} />
          <Route path="groups" element={<OrgGroups />} />
          <Route path="members" element={<OrgMembers />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <ToastProvider>
          <AuthProvider>
            <App />
          </AuthProvider>
        </ToastProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>,
)
