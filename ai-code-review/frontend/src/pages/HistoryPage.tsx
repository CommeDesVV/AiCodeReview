import { useEffect, useState } from 'react'
import { ReviewListItem, listReviews, listReviewUsers } from '../api/client'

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

const PAGE_SIZE = 10

export default function HistoryPage({ onSelectReview }: Props) {
  const [items, setItems] = useState<Item[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [page, setPage] = useState(0)
  const [users, setUsers] = useState<{ id: string; username: string; role: string }[]>([])
  const [filterUserId, setFilterUserId] = useState('')
  const [userSearch, setUserSearch] = useState('')
  const [myUserId, setMyUserId] = useState('')

  const dedupe = (list: ReviewListItem[]): Item[] =>
    list.map((item, idx) => {
      const name = item.filename
      if (!name) return { ...item, displayName: '-' }
      const sameNameAfter = list.slice(idx + 1).filter(i => i.filename === name).length
      return { ...item, displayName: sameNameAfter > 0 ? name + '-' + sameNameAfter : name }
    })

  const load = async (userId?: string) => {
    setLoading(true)
    try {
      const res = await listReviews(0, 1000, userId)  // fetch all for client-side pagination
      setItems(dedupe(res.items))
      setTotal(res.total)
    } catch { /* ignore */ }
    setLoading(false)
  }

  const totalPages = Math.ceil(items.length / PAGE_SIZE)
  const paged = items.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE)

  // Fetch users list for admin filter — default to current admin's own reviews
  useEffect(() => {
    listReviewUsers().then(res => {
      setUsers(res.users)
      setMyUserId(res.current_user_id)
      setFilterUserId(res.current_user_id)
      load(res.current_user_id)
    }).catch(() => { load() })  // non-admin: fallback to all reviews
  }, [])

  if (loading) return <div className="page"><div className="loading">Loading...</div></div>

  return (
    <div className="page">
      <div className="history-header-bar">
        <h2>Review History {total > 0 && <span className="history-total">({total})</span>}</h2>
        {users.length > 0 && (
          <div style={{display:'flex',gap:6,alignItems:'center'}}>
            <div className="user-search-wrap">
              <input className="input" placeholder="搜索用户..." value={userSearch}
                onChange={e => setUserSearch(e.target.value)}
                style={{width:160}} />
              {userSearch.length > 0 && (
                <div className="user-search-dropdown">
                {users.filter(u => u.username.toLowerCase().includes(userSearch.toLowerCase())).map(u => (
                  <div key={u.id} className={`user-search-item ${filterUserId === u.id ? 'active' : ''}`}
                    onClick={() => { setUserSearch(u.username); setFilterUserId(u.id); load(u.id); setUserSearch('') }}>
                    {u.username} <span className="user-search-role">({u.role})</span>
                  </div>
                ))}
                {users.filter(u => u.username.toLowerCase().includes(userSearch.toLowerCase())).length === 0 && (
                  <div className="user-search-item disabled">无匹配用户</div>
                )}
              </div>
            )}
            </div>
            {filterUserId && filterUserId !== myUserId && <button className="btn secondary small" onClick={() => { setUserSearch(''); setFilterUserId(myUserId); load(myUserId) }}>回到自己</button>}
          </div>
        )}
      </div>

      {items.length === 0 ? (
        <div className="empty-state">No reviews yet. Create your first review!</div>
      ) : (
        <>
          <div className="history-list">
            <div className="history-header">
              <span>Source</span>
              <span>File</span>
              <span>Status</span>
              <span>Findings / Accepted</span>
              <span>Tokens</span>
              <span>Date</span>
              <span>Issues</span>
            </div>
            {paged.map(r => (
              <div key={r.id} className="history-row" onClick={() => onSelectReview(r.id)}>
                <span>{r.source_type}</span>
                <span className="history-filename" title={r.filename || ''}>{r.displayName}</span>
                <span style={{ color: STATUS_COLORS[r.status] || '#6b7280' }}>{r.status}</span>
                <span>{r.total_findings} / {r.accepted}</span>
                <span>{r.input_tokens + r.output_tokens}</span>
                <span>{new Date(r.created_at + 'Z').toLocaleString()}</span>
                <span className="history-findings">
                  {r.top_findings && r.top_findings.length > 0 ? r.top_findings.map((f, i) => (
                    <span key={i} className={`finding-tag ${f.severity === '严重' ? 'critical' : f.severity === '一般' ? 'high' : 'medium'}`}>
                      [{f.severity}] {f.title}
                    </span>
                  )) : '-'}
                </span>
              </div>
            ))}
          </div>

          {totalPages > 1 && (
            <div className="history-pagination">
              <button className="btn secondary small" disabled={page === 0} onClick={() => setPage(p => p - 1)}>Prev</button>
              <span className="history-page-info">
                <input className="page-jump" type="number" min={1} max={totalPages} value={page + 1}
                  onChange={e => { const v = parseInt(e.target.value); if (v >= 1 && v <= totalPages) setPage(v - 1) }}
                  style={{ width: 40, textAlign: 'center' }} /> / {totalPages}
              </span>
              <button className="btn secondary small" disabled={page >= totalPages - 1} onClick={() => setPage(p => p + 1)}>Next</button>
            </div>
          )}
        </>
      )}
    </div>
  )
}
