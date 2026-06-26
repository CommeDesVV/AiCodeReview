import { useEffect, useState } from 'react'
import DiffSection from '../components/DiffSection'
import FileTree from '../components/FileTree'
import { FindingOut, ReviewDetail, getReview, updateFinding, retryReview, cancelReview, notifyWebhook } from '../api/client'

interface Props {
  sessionId: string
  onBack: () => void
}

const SEVERITY_COLORS: Record<string, string> = {
  严重: '#dc2626',
  一般: '#ea580c',
  建议: '#2563eb',
}

const SEVERITY_FILTERS = ['全部', '严重', '一般', '建议'] as const

export default function ReviewPage({ sessionId, onBack }: Props) {
  const [review, setReview] = useState<ReviewDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notifying, setNotifying] = useState(false)
  const [severityFilter, setSeverityFilter] = useState<string>('全部')
  const [findingPage, setFindingPage] = useState(0)
  const [selectedFile, setSelectedFile] = useState('')
  const PAGE_SIZE = 5

  const fetchReview = async () => {
    try {
      const data = await getReview(sessionId)
      setReview(data)
      return data
    } catch (e: any) {
      setError(e.message)
      return null
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchReview().then(data => {
      if (data && (data.status === 'pending' || data.status === 'processing')) {
        let pollTimer: ReturnType<typeof setInterval> | null = null
        let wsFailed = false

        const startPoll = () => {
          if (pollTimer) return
          pollTimer = setInterval(async () => {
            const d = await getReview(sessionId)
            setReview(d)
            if (d.status === 'completed' || d.status === 'failed') {
              if (pollTimer !== null) { clearInterval(pollTimer); pollTimer = null }
            }
          }, 10000)
        }

        // WebSocket as primary update channel
        try {
          const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
          const ws = new WebSocket(proto + '//' + window.location.host + '/api/ws/' + sessionId)
          ws.onmessage = () => { fetchReview(); ws.close() }
          ws.onerror = () => { wsFailed = true }
          ws.onclose = () => { if (wsFailed) startPoll() }
        } catch { wsFailed = true }

        // Fallback: start polling if WS didn't connect within 2s
        const fallbackTimer = setTimeout(() => { if (wsFailed) startPoll() }, 2000)

        return () => {
          if (pollTimer) clearInterval(pollTimer)
          clearTimeout(fallbackTimer)
        }
      }
    })
  }, [sessionId])

  const refresh = async () => {
    const data = await getReview(sessionId)
    setReview(data)
  }

  const handleStatus = async (finding: FindingOut, status: 'accepted' | 'rejected' | 'pending') => {
    await updateFinding(sessionId, finding.id, { status })
    await refresh()
  }

  const handleCancel = async () => {
    if (!confirm('确定取消本次审查？')) return
    try {
      await cancelReview(sessionId)
      await refresh()
    } catch (e: any) {
      alert('取消失败: ' + e.message)
    }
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
  const filteredFindings = severityFilter === '全部'
    ? review.findings
    : review.findings.filter(f => f.severity === severityFilter)
  const fileFiltered = selectedFile
    ? filteredFindings.filter(f => f.file_path === selectedFile)
    : filteredFindings
  const totalPages = Math.ceil(fileFiltered.length / PAGE_SIZE)
  const pagedFindings = fileFiltered.slice(findingPage * PAGE_SIZE, (findingPage + 1) * PAGE_SIZE)
  const byFile = groupByFile(pagedFindings)
  const pendingCount = filteredFindings.filter(f => f.status === 'pending').length
  const allReviewed = pendingCount === 0 && filteredFindings.length > 0

  return (
    <div className="page">
      <div className="review-header">
        <div>
          <h2>Review Details</h2>
          <span className={`badge ${review.status}`}>{review.status}</span>
          <span className="badge source">{review.source_type}</span>
          {review.parent_session_id && <span className="badge" style={{background:"#422006",color:"#facc15"}}>对比模式</span>}
        </div>
        <div className="review-actions">
          {review.status === 'completed' && (
            <div className="export-group">
              <button className="btn secondary" onClick={() => exportReview(sessionId, 'md')}>MD</button>
              <button className="btn secondary" onClick={() => exportReview(sessionId, 'json')}>JSON</button>
              <button className="btn secondary" onClick={() => exportReview(sessionId, 'pdf')}>PDF</button>
            </div>
          )}
          {isProcessing && (
            <button className="btn secondary" onClick={handleCancel} style={{ borderColor: '#dc2626', color: '#dc2626' }}>
              Cancel
            </button>
          )}
          <button className="btn secondary" onClick={onBack}>Back</button>
        </div>
      </div>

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
              <div className="card-value">{review.input_tokens + review.output_tokens}</div>
              <div className="card-label">Tokens (in+out)</div>
            </div>
          </div>

          {review.parent_session_id && review.status === 'completed' && <DiffSection sessionId={sessionId} severityFilter={severityFilter} />}

          {review.summary && <SummaryBox text={review.summary} />}

          {/* Severity filter */}
          <div className="severity-filter">
            {SEVERITY_FILTERS.map(s => (
              <button key={s} className={`filter-btn ${severityFilter === s ? 'active' : ''}`}
                style={s !== '全部' ? { borderColor: SEVERITY_COLORS[s] || '#666', color: severityFilter === s ? '#fff' : SEVERITY_COLORS[s] || '#ccc' } : {}}
                onClick={() => { setSeverityFilter(s); setFindingPage(0) }}>
                {s}{s !== '全部' ? ` (${review.findings.filter(f => f.severity === s).length})` : ''}
              </button>
            ))}
          </div>

          {filteredFindings.length > 0 && (
            <div className="review-layout">
              <div className="review-sidebar">
                <FileTree
                  files={review.file_list?.length ? review.file_list : [...new Set(review.findings.map(f => f.file_path))].sort()}
                  findingCounts={(() => {
                    const counts: Record<string, number> = {}
                    for (const f of filteredFindings) {
                      counts[f.file_path] = (counts[f.file_path] || 0) + 1
                    }
                    return counts
                  })()}
                  selectedFile={selectedFile}
                  onSelect={(path) => { setSelectedFile(path); setFindingPage(0) }}
                />
              </div>
              <div className="review-content">
                {selectedFile && (
                  <div className="file-header" style={{ marginTop: 0 }}>
                    {selectedFile}
                    <span className="finding-count">{fileFiltered.length} finding(s)</span>
                  </div>
                )}

                {Object.entries(byFile).map(([filePath, findings]) => (
                  <div key={filePath} className="file-group">
                    {!selectedFile && (
                      <h3 className="file-header">
                        {filePath}
                        <span className="finding-count">{findings.length} finding(s)</span>
                      </h3>
                    )}
                    {findings.map(f => (
                      <div key={f.id} className={`finding-card ${f.status}`}>
                        <div className="finding-meta">
                          <span
                            className="severity-tag"
                            style={{ backgroundColor: SEVERITY_COLORS[f.severity] || '#6b7280' }}
                          >
                            {f.severity}
                          </span>
                          <span className="category-tag">{f.category}</span>
                          <span className="lines">L{f.line_start}-{f.line_end}</span>
                          {f.status !== 'pending' && (
                            <span className={`status-tag ${f.status}`}>{f.status}</span>
                          )}
                        </div>
                        <div className="finding-title">{f.title}</div>
                        <div className="finding-desc">{f.description}</div>
                        {f.code_snippet && (
                          <details className="code-snippet-wrap">
                            <summary className="code-snippet-toggle">查看源代码</summary>
                            <pre className="code-snippet">{f.code_snippet}</pre>
                          </details>
                        )}
                        {f.suggested_fix && (
                          <div className="suggested-fix-wrap">
                            <div className="suggested-fix-header">
                              <span className={`suggested-fix-tag ${f.severity === '建议' ? 'snippet' : 'complete'}`}>
                                {f.severity === '建议' ? '代码片段' : '完整代码'}
                              </span>
                              <button className="copy-btn" onClick={() => navigator.clipboard.writeText(f.suggested_fix!)}>
                                复制代码
                              </button>
                            </div>
                            <pre className="suggested-fix">{f.suggested_fix}</pre>
                          </div>
                        )}

                        <div className="finding-actions">
                          {f.status === 'pending' ? (
                            <>
                              <button className="btn accept" onClick={() => handleStatus(f, 'accepted')}>
                                ✓ Accept
                              </button>
                              <button className="btn reject" onClick={() => handleStatus(f, 'rejected')}>
                                ✗ Reject
                              </button>
                            </>
                          ) : (
                            <button className="btn secondary" onClick={() => handleStatus(f, 'pending')}>
                              ↩ Undo
                            </button>
                          )}
                        </div>

                        {f.human_note && (
                          <div className="human-note">
                            <strong>Note:</strong> {f.human_note}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                ))}

                {totalPages > 1 && (
                  <div className="history-pagination" style={{ marginTop: 16 }}>
                    <button className="btn secondary small" disabled={findingPage === 0} onClick={() => setFindingPage(p => p - 1)}>Prev</button>
                    <span className="history-page-info">
                      <input className="page-jump" type="number" min={1} max={totalPages} value={findingPage + 1}
                        onChange={e => { const v = parseInt(e.target.value); if (v >= 1 && v <= totalPages) setFindingPage(v - 1) }}
                        style={{ width: 40, textAlign: 'center' }} /> / {totalPages}
                    </span>
                    <button className="btn secondary small" disabled={findingPage >= totalPages - 1} onClick={() => setFindingPage(p => p + 1)}>Next</button>
                  </div>
                )}

                {totalPages > 0 && (
                  <div style={{ textAlign: 'center', color: '#64748b', fontSize: 13, marginTop: 8 }}>
                    {fileFiltered.length} finding(s){filteredFindings.length > fileFiltered.length ? ` (filtered from ${filteredFindings.length})` : ''}
                  </div>
                )}
              </div>
            </div>
          )}

          {allReviewed && (
            <div className="webhook-section">
              <button className="btn primary" onClick={handleNotify} disabled={notifying}>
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
        <div className="error-msg">
          {review.summary || '审查失败'}{' '}
          <button className="btn primary" onClick={async () => { await retryReview(sessionId); window.location.reload(); }}>
            Retry Review
          </button>
        </div>
      )}
    </div>
  )
}

function SummaryBox({ text }: { text: string }) {
  const paragraphs = text.split('\n').filter(Boolean)
  return (
    <div className="summary-text">
      <strong>Summary</strong>
      {paragraphs.map((p, i) => <p key={i}>{p}</p>)}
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

async function exportReview(sessionId: string, format: string) {
  try {
    const token = localStorage.getItem('review_token')
    const headers: Record<string, string> = {}
    if (token) headers['Authorization'] = `Bearer ${token}`
    const res = await fetch(`/api/review/${sessionId}/export?format=${format}`, { headers })
    if (!res.ok) throw new Error(`Export failed: ${res.status}`)
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `review-${sessionId}.${format === 'md' ? 'md' : format === 'json' ? 'json' : 'pdf'}`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  } catch (e: any) {
    alert('Export failed: ' + e.message)
  }
}
