import { useState } from 'react'
import { login, register, setToken } from '../api/client'

interface Props {
  onLogin: () => void
}

export default function LoginPage({ onLogin }: Props) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const handleSubmit = async () => {
    setLoading(true)
    setError('')
    try {
      const fn = mode === 'login' ? login : register
      const res = await fn(username, password)
      setToken(res.access_token)
      onLogin()
    } catch (e: any) {
      setError(e.message || 'Operation failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="page login-page">
      <div className="login-card">
        <div className="login-logo">◉</div>
        <h2>Code Review Platform</h2>
        <p className="login-subtitle">{mode === 'login' ? 'Sign in to your account' : 'Create a new account'}</p>

        <input
          className="input wide"
          placeholder="Username"
          value={username}
          onChange={e => setUsername(e.target.value)}
        />
        <input
          className="input wide"
          type="password"
          placeholder="Password"
          value={password}
          onChange={e => setPassword(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter') handleSubmit() }}
        />

        {error && <div className="error-msg">{error}</div>}

        <button className="btn primary wide" onClick={handleSubmit} disabled={loading}>
          {loading ? 'Please wait...' : mode === 'login' ? 'Login' : 'Register'}
        </button>

        <p className="login-switch">
          {mode === 'login' ? (
            <>No account? <a href="#" onClick={e => { e.preventDefault(); setMode('register'); setError('') }}>Register</a></>
          ) : (
            <>Already have account? <a href="#" onClick={e => { e.preventDefault(); setMode('login'); setError('') }}>Login</a></>
          )}
        </p>
      </div>
    </div>
  )
}
