import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { ArrowRight, Sparkles } from 'lucide-react'
import { errorMessage } from '../api/client'
import { useAuth } from '../contexts/useAuth'

export function AuthPage({ mode }: { mode: 'login' | 'register' }) {
  const { token, login, register } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const isRegister = mode === 'register'

  if (token) return <Navigate to="/" replace />

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      if (isRegister) await register(email.trim(), password, name)
      else await login(email.trim(), password)
      navigate('/', { replace: true })
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="auth-page">
      <section className="auth-art">
        <div className="brand brand-light"><span className="brand-mark"><Sparkles size={20} /></span><span>Twiggy <b>Genie</b></span></div>
        <div className="auth-art-copy">
          <span className="eyebrow">A little magic for mealtime</span>
          <h1>Good food,<br />thoughtfully found.</h1>
          <p>Tell Genie what you love. Your preferences and dietary needs stay at the heart of every suggestion.</p>
        </div>
        <div className="art-stamp"><span>Made for</span><strong>your table</strong><span>with care ✦</span></div>
      </section>
      <section className="auth-form-side">
        <div className="auth-form-wrap">
          <span className="eyebrow">{isRegister ? 'Create your account' : 'Welcome back'}</span>
          <h2>{isRegister ? 'Start your food journey' : 'Sign in to Twiggy Genie'}</h2>
          <p className="muted">{isRegister ? 'Set up your account to save your preferences.' : 'Your next favourite meal is a message away.'}</p>
          <form onSubmit={(event) => void submit(event)} className="form-stack">
            {isRegister && (
              <label>Full name<input autoComplete="name" maxLength={200} value={name} onChange={(event) => setName(event.target.value)} placeholder="How should Genie address you?" /></label>
            )}
            <label>Email address<input required type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@example.com" /></label>
            <label>Password<input required type="password" minLength={isRegister ? 8 : 1} maxLength={128} autoComplete={isRegister ? 'new-password' : 'current-password'} value={password} onChange={(event) => setPassword(event.target.value)} placeholder={isRegister ? 'At least 8 characters' : 'Your password'} /></label>
            {error && <p className="inline-error" role="alert">{error}</p>}
            <button className="button-primary auth-submit" type="submit" disabled={busy}>
              {busy ? 'Please wait…' : isRegister ? 'Create account' : 'Sign in'} <ArrowRight size={17} />
            </button>
          </form>
          <p className="auth-switch">{isRegister ? 'Already have an account?' : 'New to Twiggy Genie?'}{' '}
            <Link to={isRegister ? '/login' : '/register'}>{isRegister ? 'Sign in' : 'Create an account'}</Link>
          </p>
          <small className="auth-privacy">Your session is kept in this browser tab and sent only to your configured API.</small>
        </div>
      </section>
    </main>
  )
}
