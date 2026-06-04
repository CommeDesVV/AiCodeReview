import { useEffect, useState } from 'react'
import { ReviewListItem, listReviews } from '../api/client'

interface Props {
  onSelectReview: (id: string) => void
}

const STATUS_COLORS: Record<string, string> = {
  completed: '#16a34a',
  processing: '#ca8a04',
  pending: '#6b7280',
  failed: '#dc2626',
}

export default function HistoryPage({ onSelectReview }: Props) {
  const [reviews, setReviews] = useState<ReviewListItem[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    listReviews()
      .then(setReviews)
      .catch(console.error)
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <div className="page"><div className="loading">Loading...</div></div>

  if (reviews.length === 0) {
    return (
      <div className="page">
        <h2>Review History</h2>
        <div className="empty-state">No reviews yet. Create your first review!</div>
      </div>
    )
  }

  return (
    <div className="page">
      <h2>Review History</h2>
      <div className="history-list">
        <div className="history-header">
          <span>ID</span>
          <span>Source</span>
          <span>Status</span>
          <span>Findings</span>
          <span>Accepted</span>
          <span>Cost</span>
          <span>Date</span>
        </div>
        {reviews.map(r => (
          <div
            key={r.id}
            className="history-row"
            onClick={() => onSelectReview(r.id)}
          >
            <code>{r.id.slice(0, 8)}...</code>
            <span>{r.source_type}</span>
            <span style={{ color: STATUS_COLORS[r.status] || '#6b7280' }}>{r.status}</span>
            <span>{r.total_findings}</span>
            <span>{r.accepted}</span>
            <span>${r.cost.toFixed(4)}</span>
            <span>{new Date(r.created_at).toLocaleString()}</span>
          </div>
        ))}
      </div>
    </div>
  )
}
