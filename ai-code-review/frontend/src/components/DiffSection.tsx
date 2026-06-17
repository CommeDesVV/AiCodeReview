import { useEffect, useState } from 'react'
import { DiffResult, getReviewDiff } from '../api/client'

interface Props {
  sessionId: string
}

const SEVERITY_COLORS: Record<string, string> = {
  严重: '#dc2626',
  一般: '#ea580c',
  建议: '#2563eb',
}

export default function DiffSection({ sessionId }: Props) {
  const [diff, setDiff] = useState<DiffResult | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const fetchDiff = async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await getReviewDiff(sessionId)
      setDiff(data)
    } catch (e: any) {
      setError(e.message || 'Failed to load diff')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchDiff()
  }, [sessionId])

  if (loading) return <div className="loading">Loading diff...</div>
  if (error) return (
    <div className="diff-section">
      <h3>与上次审查对比</h3>
      <div className="error-msg">
        {error}
        <button className="btn secondary" onClick={fetchDiff} style={{ marginLeft: 12 }}>
          重试
        </button>
      </div>
    </div>
  )
  if (!diff) return null

  return (
    <div className="diff-section">
      <h3>与上次审查对比</h3>
      {diff.fixed_count === 0 && diff.remaining_count === 0 && diff.new_count === 0 && <p style={{color:"#94a3b8"}}>No changes detected between reviews.</p>}
      <div className="diff-cards">
        {diff.fixed_count > 0 && (
          <div className="diff-card fixed">
            <div className="diff-card-title">已解决 {diff.fixed_count} 个</div>
            {diff.fixed.map((f, i) => (
              <div key={i} className="diff-item">
                <span className="severity-tag" style={{ backgroundColor: SEVERITY_COLORS[f.severity] || '#6b7280' }}>
                  {f.severity}
                </span>
                {f.title}
              </div>
            ))}
          </div>
        )}
        {diff.remaining_count > 0 && (
          <div className="diff-card remaining">
            <div className="diff-card-title">仍有 {diff.remaining_count} 个</div>
            {diff.remaining.map((r, i) => (
              <div key={i} className="diff-item">
                <span className="severity-tag" style={{ backgroundColor: SEVERITY_COLORS[r.old.severity] || '#6b7280' }}>
                  {r.old.severity}
                </span>
                {r.old.title}
              </div>
            ))}
          </div>
        )}
        {diff.new_count > 0 && (
          <div className="diff-card new-found">
            <div className="diff-card-title">新发现 {diff.new_count} 个</div>
            {diff.new.map((f, i) => (
              <div key={i} className="diff-item">
                <span className="severity-tag" style={{ backgroundColor: SEVERITY_COLORS[f.severity] || '#6b7280' }}>
                  {f.severity}
                </span>
                {f.title}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}