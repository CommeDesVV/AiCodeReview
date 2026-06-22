import { useEffect, useState } from 'react'
import { DiffResult, getReviewDiff } from '../api/client'

interface Props {
  sessionId: string
  severityFilter?: string
}

const SEVERITY_COLORS: Record<string, string> = {
  严重: '#dc2626',
  一般: '#ea580c',
  建议: '#2563eb',
}

export default function DiffSection({ sessionId, severityFilter }: Props) {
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

  const filterBy = (items: any[] | { old: any; new: any }[], key: string) => {
    if (!severityFilter || severityFilter === '全部') return items
    return items.filter((item: any) => {
      if (item.old && item.new) return item.new[key] === severityFilter
      return item[key] === severityFilter
    })
  }

  const fixed = filterBy(diff.fixed, 'severity') as any[]
  const remaining = filterBy(diff.remaining, 'severity') as { old: any; new: any }[]
  const new_ = filterBy(diff.new, 'severity') as any[]

  return (
    <div className="diff-section">
      <h3>与上次审查对比</h3>
      {fixed.length === 0 && remaining.length === 0 && new_.length === 0 && <p style={{color:"#94a3b8"}}>No changes detected between reviews.</p>}
      <div className="diff-cards">
        {fixed.length > 0 && (
          <div className="diff-card fixed">
            <div className="diff-card-title">已解决 {fixed.length} 个</div>
            {fixed.map((f, i) => (
              <div key={i} className="diff-item">
                <span className="severity-tag" style={{ backgroundColor: SEVERITY_COLORS[f.severity] || '#6b7280' }}>
                  {f.severity}
                </span>
                {f.title}
              </div>
            ))}
          </div>
        )}
        {remaining.length > 0 && (
          <div className="diff-card remaining">
            <div className="diff-card-title">仍有 {remaining.length} 个</div>
            {remaining.map((r, i) => (
              <div key={i} className="diff-item">
                <span className="severity-tag" style={{ backgroundColor: SEVERITY_COLORS[r.new.severity] || '#6b7280' }}>
                  {r.new.severity}
                </span>
                {r.new.title}
              </div>
            ))}
          </div>
        )}
        {new_.length > 0 && (
          <div className="diff-card new-found">
            <div className="diff-card-title">新发现 {new_.length} 个</div>
            {new_.map((f, i) => (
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