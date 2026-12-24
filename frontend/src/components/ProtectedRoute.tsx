import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from '../contexts/useAuth'

export function ProtectedRoute() {
  const { loading, token } = useAuth()
  if (loading) return <div className="page-loading" role="status">Loading your Genie…</div>
  return token ? <Outlet /> : <Navigate to="/login" replace />
}
