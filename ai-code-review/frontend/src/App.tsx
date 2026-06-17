import { useState } from 'react'
import ErrorBoundary from './components/ErrorBoundary'
import UploadPage from './pages/UploadPage'
import ReviewPage from './pages/ReviewPage'
import HistoryPage from './pages/HistoryPage'

type Page = 'upload' | 'review' | 'history'

export default function App() {
  const [page, setPage] = useState<Page>('upload')
  const [activeReviewId, setActiveReviewId] = useState<string | null>(null)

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
        </main>
      </div>
    </ErrorBoundary>
  )
}
