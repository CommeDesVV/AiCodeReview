import { useEffect, useState } from 'react'
import { ReviewListItem, listReviews } from '../api/client'

interface Props {
  onSelectReview: (id: string) => void
}

interface Item extends ReviewListItem {
  displayName: string
}

const STATUS_COLORS: Record<string, string> = {
  completed: '#16a34a',
  processing: '#ca8a04',
  pending: '#6b7280',
  failed: '#dc2626',
}

const PAGE_SIZE = 20

export default function HistoryPage({ onSelectReview }: Props) {
  const [items, setItems] = useState<Item[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [loadingMore, setLoadingMore] = useState(false)

  const dedupe = (list: ReviewListItem[]): Item[] =>
    list.map((item, idx) => {
      const name = item.filename
      if (!name) return { ...item, displayName: '-' }
      const sameNameAfter = list.slice(idx + 1).filter(i => i.filename === name).length
      return { ...item, displayName: sameNameAfter > 0 ? name + '-' + sameNameAfter : name }
    })

  const load = async () => {
    setLoading(true)
    try {
      const res = await listReviews(0, PAGE_SIZE)
      setItems(dedupe(res.items))
      setTotal(res.total)
    } catch { /* ignore */ }
    setLoading(false)
  }

  const loadMore = async () => {
    setLoadingMore(true)
    try {
      const res = await listReviews(items.length, PAGE_SIZE)
      setItems(prev => dedupe([...prev, ...res.items]))
    } catch { /* ignore */ }
    setLoadingMore(false)
  }

  useEffect(() => { load() }, [])

  if (loading) return <div className="page"><div className="loading">Loading...</div></div>

  return (
    <div className="page">
      <h2>Review History {total > 0 && <span className="history-total">({total})</span>}</h2>

      {items.length === 0 ? (
        <div className="empty-state">No reviews yet. Create your first review!</div>
      ) : (
        <>
          <div className="history-list">
            <div className="history-header">
              <span>Source</span>
              <span>File</span>
              <span>Status</span>
              <span>Findings</span>
              <span>Accepted</span>
              <span>Tokens</span>
              <span>Date</span>
            </div>
            {items.map(r => (
              <div key={r.id} className="history-row" onClick={() => onSelectReview(r.id)}>
                <span>{r.source_type}</span>
                <span className="history-filename" title={r.filename || ''}>{r.displayName}</span>
                <span style={{ color: STATUS_COLORS[r.status] || '#6b7280' }}>{r.status}</span>
                <span>{r.total_findings}</span>
                <span>{r.accepted}</span>
                <span>{r.input_tokens + r.output_tokens}</span>
                <span>{new Date(r.created_at).toLocaleString()}</span>
              </div>
            ))}
          </div>

          {items.length < total && (
            <div className="load-more-wrap">
              <button className="btn secondary" onClick={loadMore} disabled={loadingMore}>
                {loadingMore ? 'Loading...' : `Load More (${items.length}/${total})`}
              </button>
            </div>
          )}
        </>
      )}
    </div>
  )
}
