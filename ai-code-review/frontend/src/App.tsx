import { useEffect, useState } from 'react'
import ErrorBoundary from './components/ErrorBoundary'
import { isLoggedIn, clearToken, setStoredRole, getStoredRole } from './api/client'
import LoginPage from './pages/LoginPage'
import UploadPage from './pages/UploadPage'
import ReviewPage from './pages/ReviewPage'
import HistoryPage from './pages/HistoryPage'
import AdminPage from './pages/AdminPage'
import RulesPage from './pages/RulesPage'
import RankingPage from './pages/RankingPage'
import DashboardPage from './pages/DashboardPage'
import CicdPage from './pages/CicdPage'

type Page = 'upload' | 'review' | 'history' | 'admin' | 'rules' | 'dashboard' | 'ranking' | 'cicd'

export default function App() {
  const [loggedIn, setLoggedIn] = useState(false)
  const [page, setPage] = useState<Page>('dashboard')
  const [activeReviewId, setActiveReviewId] = useState<string | null>(null)
  const [isAdmin, setIsAdmin] = useState(() => getStoredRole() === 'admin')

  // Called after login or on initial load to check auth state
  const initAuth = (token?: string) => {
    const t = token || localStorage.getItem('review_token')
    const headers: Record<string, string> = {}
    if (t) headers['Authorization'] = 'Bearer ' + t
    fetch('/api/auth/me', { headers })
      .then(r => {
        if (r.status === 418) { setLoggedIn(true); return }           // auth off
        if (r.status === 401) { clearToken(); setLoggedIn(false); return } // need login
        return r.json().then(u => {
          setStoredRole(u.role)
          if (u.role === 'admin') setIsAdmin(true)
          setLoggedIn(true)
        })
      })
      .catch(() => setLoggedIn(true))  // network err → allow entry
  }

  useEffect(() => { initAuth() }, [])

  const handleLogin = () => {
    setPage('upload')
    setActiveReviewId(null)
    initAuth(localStorage.getItem('review_token') || undefined)
  }

  if (!loggedIn) {
    return (
      <ErrorBoundary>
        <LoginPage onLogin={handleLogin} />
      </ErrorBoundary>
    )
  }

  return (
    <ErrorBoundary>
      <div className="app">
        <header className="header">
          <div className="header-inner">
            <h1 className="logo" onClick={() => { setPage('upload'); setActiveReviewId(null) }}>
              Code Review Platform
            </h1>
            <nav className="nav">
              <button
                className={`nav-btn ${page === 'upload' ? 'active' : ''}`}
                onClick={() => { setPage('upload'); setActiveReviewId(null) }}
              >
                + New Review
              </button>
              <button
                className={`nav-btn ${page === 'history' ? 'active' : ''}`}
                onClick={() => setPage('history')}
              >
                History
              </button>
              <button className={`nav-btn ${page === 'dashboard' ? 'active' : ''}`} onClick={() => setPage('dashboard')}>Dashboard</button>
              <button className={`nav-btn ${page === 'cicd' ? 'active' : ''}`} onClick={() => setPage('cicd')}>CI/CD</button>
              {isAdmin && (<>
                <button className={`nav-btn ${page === 'ranking' ? 'active' : ''}`} onClick={() => setPage('ranking')}>Ranking</button>
                <button className={`nav-btn ${page === 'admin' ? 'active' : ''}`} onClick={() => setPage('admin')}>Admin</button>
                <button className={`nav-btn ${page === 'rules' ? 'active' : ''}`} onClick={() => setPage('rules')}>Rules</button>
              </>)}
              <button
                className="nav-btn"
                onClick={() => { clearToken(); setIsAdmin(false); setLoggedIn(false) }}
                title="Logout"
              >
                Logout
              </button>
            </nav>
          </div>
        </header>

        <main className="main">
          {page === 'upload' && (
            <UploadPage
              onReviewCreated={(id) => {
                setActiveReviewId(id)
                setPage('review')
              }}
            />
          )}
          {page === 'review' && activeReviewId && (
            <ReviewPage
              sessionId={activeReviewId}
              onBack={() => setPage('history')}
            />
          )}
          {page === 'history' && (
            <HistoryPage
              onSelectReview={(id) => {
                setActiveReviewId(id)
                setPage('review')
              }}
            />
          )}
          {page === 'dashboard' && <DashboardPage />}
          {page === 'ranking' && <RankingPage />}
          {page === 'admin' && <AdminPage />}
          {page === 'rules' && <RulesPage />}
          {page === 'cicd' && <CicdPage />}
        </main>
      </div>
    </ErrorBoundary>
  )
}
