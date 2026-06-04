import React from 'react'
import { signup, login } from '../api'

export default function Login({ onAuth }: { onAuth: (token: string) => void }) {
  const [email, setEmail] = React.useState('')
  const [password, setPassword] = React.useState('')
  const [isSignup, setIsSignup] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)
  const [loading, setLoading] = React.useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    setError(null)
    try {
      const token = isSignup ? await signup(email, password) : await login(email, password)
      onAuth(token)
    } catch (err: any) {
      const detail = err?.response?.data?.detail
      if (Array.isArray(detail)) {
        setError(detail.map((item: any) => item.msg).join(', '))
      } else {
        setError(detail || 'Authentication failed')
      }
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-panel">
        <div className="auth-hero">
          <span className="eyebrow">Document Q&A</span>
          <h2>Ask questions grounded in your files</h2>
          <p>
            Upload PDFs or text, then chat with an AI assistant that cites passages from your
            personal document library.
          </p>
          <ul className="feature-list">
            <li>Secure per-user document storage</li>
            <li>Semantic search with pgvector</li>
            <li>Source-backed answers</li>
          </ul>
        </div>
        <div className="auth-card">
          <div className="auth-card-header">
            <h3>{isSignup ? 'Create account' : 'Welcome back'}</h3>
            <p>
              {isSignup
                ? 'Password must be 8+ chars with uppercase and a digit.'
                : 'Sign in to access your document library.'}
            </p>
          </div>
          <form onSubmit={handleSubmit} className="auth-form">
            <label htmlFor="email">Email</label>
            <input
              id="email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              required
            />
            <label htmlFor="password">Password</label>
            <input
              id="password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password"
              required
              minLength={8}
            />
            <button type="submit" disabled={loading}>
              {loading ? 'Please wait...' : isSignup ? 'Create account' : 'Sign in'}
            </button>
          </form>
          <button onClick={() => setIsSignup(!isSignup)} className="auth-switch" type="button">
            {isSignup ? 'Already have an account? Sign in' : 'New here? Create an account'}
          </button>
          {error && <div className="error">{error}</div>}
        </div>
      </div>
    </div>
  )
}
