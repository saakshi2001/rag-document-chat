import React, { useState, useEffect } from 'react'
import { Routes, Route, Link, useNavigate, useLocation } from 'react-router-dom'
import Login from './pages/Login'
import Upload from './pages/Upload'
import Chat from './pages/Chat'
import ErrorBoundary from './components/ErrorBoundary'
import { setAuthToken, checkHealth, onSessionExpired } from './api'

export default function App() {
  const [token, setToken] = useState<string | null>(() => {
    // Attach the saved token before any page makes its first request.
    const saved = localStorage.getItem('token')
    setAuthToken(saved)
    return saved
  })
  const [health, setHealth] = useState<string>('checking')
  const [model, setModel] = useState<string | null>(null)
  const navigate = useNavigate()
  const location = useLocation()

  useEffect(() => {
    setAuthToken(token)
    if (!token) {
      navigate('/login')
    } else if (location.pathname === '/login') {
      navigate('/upload')
    }
  }, [token, location.pathname, navigate])

  useEffect(() => {
    checkHealth()
      .then((resp) => {
        setModel(resp.model)
        setHealth(resp.status === 'healthy' && !resp.llm ? 'no-model' : resp.status)
      })
      .catch(() => setHealth('offline'))
  }, [])

  const [healthLabel, healthTitle] = {
    healthy: ['Ready', `Answers are written by ${model}`],
    'no-model': [
      'Model offline',
      model
        ? `The API works, but ${model} is not available, so answers will only show excerpts`
        : 'No language model is configured, so answers will only show excerpts',
    ],
    unhealthy: ['API issue', 'Backend responded but database check failed'],
    checking: ['Checking…', 'Checking backend health'],
  }[health] ?? ['API offline', 'Cannot reach the backend API']

  const handleLogout = () => {
    setToken(null)
    setAuthToken(null)
    localStorage.removeItem('token')
    sessionStorage.removeItem('chat')
    navigate('/login')
  }

  useEffect(() => onSessionExpired(handleLogout), [])

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="brand-block">
          <span className="app-logo">RAG</span>
          <div>
            <h1>DocQuery</h1>
            <p>Upload documents · Ask questions · Get cited answers</p>
          </div>
        </div>
        {token && (
          <nav className="top-nav">
            <Link to="/upload" className={location.pathname.startsWith('/upload') ? 'active' : ''}>
              Upload
            </Link>
            <Link to="/chat" className={location.pathname.startsWith('/chat') ? 'active' : ''}>
              Chat
            </Link>
            <span
              className={`health-pill health-${health}`}
              title={healthTitle}
            >
              {healthLabel}
            </span>
            <button onClick={handleLogout}>Logout</button>
          </nav>
        )}
      </header>
      <main className="page-content">
        <ErrorBoundary title="Application error">
          <Routes>
            <Route
              path="/login"
              element={
                <ErrorBoundary title="Login error">
                  <Login
                    onAuth={(t) => {
                      setAuthToken(t)
                      setToken(t)
                      localStorage.setItem('token', t)
                      navigate('/upload')
                    }}
                  />
                </ErrorBoundary>
              }
            />
            <Route
              path="/upload"
              element={
                <ErrorBoundary title="Upload error">
                  <Upload />
                </ErrorBoundary>
              }
            />
            <Route
              path="/chat"
              element={
                <ErrorBoundary title="Chat error">
                  <Chat />
                </ErrorBoundary>
              }
            />
            <Route
              path="/"
              element={
                <ErrorBoundary title="Upload error">
                  <Upload />
                </ErrorBoundary>
              }
            />
          </Routes>
        </ErrorBoundary>
      </main>
    </div>
  )
}
