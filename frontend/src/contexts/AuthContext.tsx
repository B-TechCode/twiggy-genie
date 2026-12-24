import { useCallback, useEffect, useMemo, useState } from 'react'
import type { PropsWithChildren } from 'react'
import { apiRequest, ApiError } from '../api/client'
import { AuthContext } from './auth-context'
import type { User } from '../types'

interface AuthResponse {
  access_token: string
  token_type: string
  user: User
}

const SESSION_KEY = 'twiggy_genie_session_token'

export function AuthProvider({ children }: PropsWithChildren) {
  const [token, setToken] = useState<string | null>(() => sessionStorage.getItem(SESSION_KEY))
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(() => Boolean(sessionStorage.getItem(SESSION_KEY)))

  const logout = useCallback(() => {
    sessionStorage.removeItem(SESSION_KEY)
    setToken(null)
    setUser(null)
    setLoading(false)
  }, [])

  useEffect(() => {
    let active = true
    if (!token) {
      return () => { active = false }
    }
    apiRequest<User>('/auth/me', token)
      .then((profile) => { if (active) setUser(profile) })
      .catch(() => { if (active) logout() })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [logout, token])

  const saveAuth = useCallback((response: AuthResponse) => {
    if (response.token_type.toLowerCase() !== 'bearer') {
      throw new Error('The authentication server returned an unsupported token type.')
    }
    sessionStorage.setItem(SESSION_KEY, response.access_token)
    setLoading(true)
    setToken(response.access_token)
    setUser(response.user)
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    saveAuth(await apiRequest<AuthResponse>('/auth/login', null, {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }))
  }, [saveAuth])

  const register = useCallback(async (email: string, password: string, name: string) => {
    saveAuth(await apiRequest<AuthResponse>('/auth/register', null, {
      method: 'POST',
      body: JSON.stringify({ email, password, name: name.trim() || null }),
    }))
  }, [saveAuth])

  const request = useCallback(async <T,>(path: string, init?: RequestInit) => {
    if (!token) throw new ApiError('Please sign in to continue.', 401)
    try {
      return await apiRequest<T>(path, token, init)
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) logout()
      throw error
    }
  }, [logout, token])

  const value = useMemo(() => ({ token, user, loading, login, register, logout, request }),
    [token, user, loading, login, register, logout, request])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
