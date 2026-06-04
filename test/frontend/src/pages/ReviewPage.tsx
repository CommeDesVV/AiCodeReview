import { useEffect, useState } from 'react'
import { FindingOut, ReviewDetail, getReview, updateFinding, notifyWebhook } from '../api/client'

interface Props {
  sessionId: string
  onBack: () => void
}

const SEVERITY_COLORS: Record<string, string> = {
  critical: '#dc2626',
  high: '#ea580c',
  medium: '#ca8a04',
  low: '#2563eb',
  info: '#6b7280',
}

export default function ReviewPage({ sessionId, onBack }: Props) {
  const [review, setReview] = useState<ReviewDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notifying, setNotifying] = useState(false)

  const poll = async () => {
    try {
      const data = await getReview(sessionId)
      setReview(data)
      if (data.status === 'pending' || data.status === 'processing') {
        setTimeout(poll, 2000)
      }
    } catch (e: any) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { poll() }, [sessionId])

  const handleUpdate = async (finding: FindingOut, status: 'accepted' | 'rejected' | 'edited') => {
    await updateFinding(sessionId, finding.id, { status })
    const data = await getReview(sessionId)
    setReview(data)
  }

  const handleNotify = async () => {
    setNotifying(true)
    try {
      await notifyWebhook(sessionId)
      alert('Webhook notification sent!')
    } catch (e: any) {
      alert('Failed: ' + e.message)
    } finally {
      setNotifying(false)
    }
  }

  if (loading) {
    return (
      <div className="page">
        <div className="loading">Running code review...</div>
      </div>
    )
  }

  if (error) {
    return <div className="page"><div className="error-msg">{error}</div></div>
  }

  if (!review) {
    return <div className="page"><div className="loading">No data</div></div>
  }

  const isProcessing = review.status === 'pending' || review.status === 'processing'
  const byFile = groupByFile(review.findings)
  const pendingCount = review.findings.filter(f => f.status === 'pending').length
  const allReviewed = pendingCount === 0 && review.findings.length > 0

  return (
    <div className="page">
      <div className="review-header">
        <div>
          <h2>Review: <code>{sessionId.slice(0, 8)}...</code></h2>
          <span className={`badge ${review.status}`}>{review.status}</span>
          <span className="badge source">{review.source_type}</span>
        </div>
        <button className="btn secondary" onClick={onBack}>Back</button>
      </div>

      {/* Summary */}
      {review.status === 'completed' && (
        <>
          <div className="summary-cards">
            <div className="card">
              <div className="card-value">{review.overall_score ?? '-'}/10</div>
              <div className="card-label">Score</div>
            </div>
            <div className="card">
              <div className="card-value">{review.total_files}</div>
              <div className="card-label">Files</div>
            </div>
            <div className="card">
              <div className="card-value">{review.total_findings}</div>
              <div className="card-label">Findings</div>
            </div>
            <div className="card">
              <div className="card-value">{review.accepted}</div>
              <div className="card-label">Accepted</div>
            </div>
            <div className="card">
              <div className="card-value">${review.cost.toFixed(4)}</div>
              <div className="card-label">Cost</div>
            </div>
          </div>

          {review.summary && (
            <div className="summary-text">
              <strong>Summary:</strong> {review.summary}
            </div>
          )}

          {/* Findings by file */}
          {Object.entries(byFile).map(([filePath, findings]) => (
            <div key={filePath} className="file-group">
              <h3 className="file-header">
                {filePath}
                <span className="finding-count">{findings.length} finding(s)</span>
              </h3>
              {findings.map(f => (
                <div key={f.id} className={`finding-card ${f.status}`}>
                  <div className="finding-meta">
                    <span
                      className="severity-tag"
                      style={{ backgroundColor: SEVERITY_COLORS[f.severity] || '#6b7280' }}
                    >
                      {f.severity.toUpperCase()}
                    </span>
                    <span className="category-tag">{f.category}</span>
                    <span className="lines">L{f.line_start}-{f.line_end}</span>
                    {f.status !== 'pending' && (
                      <span className={`status-tag ${f.status}`}>{f.status}</span>
                    )}
                  </div>
                  <div className="finding-title">{f.title}</div>
                  <div className="finding-desc">{f.description}</div>
                  {f.suggested_fix && (
                    <pre className="suggested-fix">{f.suggested_fix}</pre>
                  )}
                  {f.status === 'pending' && (
                    <div className="finding-actions">
                      <button className="btn accept" onClick={() => handleUpdate(f, 'accepted')}>
                        ✓ Accept
                      </button>
                      <button className="btn reject" onClick={() => handleUpdate(f, 'rejected')}>
                        ✗ Reject
                      </button>
                    </div>
                  )}
                  {f.human_note && (
                    <div className="human-note">
                      <strong>Note:</strong> {f.human_note}
                    </div>
                  )}
                </div>
              ))}
            </div>
          ))}

          {/* Webhook trigger */}
          {allReviewed && (
            <div className="webhook-section">
              <button
                className="btn primary"
                onClick={handleNotify}
                disabled={notifying}
              >
                {notifying ? 'Sending...' : 'Notify CI/CD via Webhook'}
              </button>
            </div>
          )}
        </>
      )}

      {isProcessing && (
        <div className="processing">
          <div className="spinner"></div>
          <p>LLM is analyzing your code...</p>
        </div>
      )}

      {review.status === 'failed' && (
        <div className="error-msg">Review failed. Please try again.</div>
      )}
    </div>
  )
}

function groupByFile(findings: FindingOut[]): Record<string, FindingOut[]> {
  const map: Record<string, FindingOut[]> = {}
  for (const f of findings) {
    if (!map[f.file_path]) map[f.file_path] = []
    map[f.file_path].push(f)
  }
  return map
}
