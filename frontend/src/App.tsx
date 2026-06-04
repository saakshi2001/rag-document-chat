import React, { useState, useEffect } from 'react'
import { Routes, Route, Link, useNavigate, useLocation } from 'react-router-dom'
import Login from './pages/Login'
import Upload from './pages/Upload'
import Chat from './pages/Chat'
import ErrorBoundary from './components/ErrorBoundary'
import { setAuthToken, checkHealth } from './api'

export default function App() {
  const [token, setToken] = useState<string | null>(localStorage.getItem('token'))
  const [health, setHealth] = useState<string>('checking')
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
      .then((resp) => setHealth(resp.status))
      .catch(() => setHealth('offline'))
  }, [])

  const healthLabel =
    health === 'healthy'
      ? 'API online'
      : health === 'unhealthy'
        ? 'API issue'
        : health === 'checking'
          ? 'Checking…'
          : 'API offline'

  const healthTitle =
    health === 'healthy'
      ? 'Backend and database are reachable'
      : health === 'unhealthy'
        ? 'Backend responded but database check failed'
        : health === 'checking'
          ? 'Checking backend health'
          : 'Cannot reach the backend API'

  const handleLogout = () => {
    setToken(null)
    setAuthToken(null)
    localStorage.removeItem('token')
    navigate('/login')
  }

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
