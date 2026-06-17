import { useEffect, useState } from 'react'
import { createReview, uploadFile, listReviews, ReviewListItem } from '../api/client'

type Tab = 'paste' | 'upload' | 'git'

interface Props {
  onReviewCreated: (id: string) => void
}

export default function UploadPage({ onReviewCreated }: Props) {
  const [tab, setTab] = useState<Tab>('paste')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  // Paste
  const [code, setCode] = useState('')
  const [filename, setFilename] = useState('')

  // Git
  const [gitUrl, setGitUrl] = useState('')
  const [gitBranch, setGitBranch] = useState('')

  // Upload
  const [file, setFile] = useState<File | null>(null)

  // Diff-Only / Incremental
  const [incremental, setIncremental] = useState(false)

  // Parent review
  const [enableCompare, setEnableCompare] = useState(false)
  const [recentReviews, setRecentReviews] = useState<ReviewListItem[]>([])
  const [parentId, setParentId] = useState('')

  useEffect(() => {
    listReviews(0, 20).then(r => setRecentReviews(r.items)).catch(() => {})
  }, [])

  const handleSubmit = async () => {
    setLoading(true)
    setError('')
    try {
      let parentOpt: Record<string, string> = {}
      const incrementalOpt = incremental ? { incremental: true } : {}
      let resp
      if (tab === 'paste') {
        if (!code.trim()) { setError('Please paste some code'); setLoading(false); return }
        if (!filename.trim()) { setError('Filename is required'); setLoading(false); return }
        if (enableCompare && parentId) parentOpt = { parent_session_id: parentId }
        resp = await createReview({ source_type: 'paste', content: code, filename: filename || undefined, ...parentOpt })
      } else if (tab === 'upload') {
        if (!file) { setError('Please select a file'); setLoading(false); return }
        const pid = enableCompare && parentId ? parentId : undefined
        resp = await uploadFile(file, pid)
      } else {
        if (!gitUrl.trim()) { setError('Please enter a Git URL'); setLoading(false); return }
        // Auto-compare: find last completed git review for the same repo
        const prev = recentReviews
          .filter(r => r.status === 'completed' && r.source_type === 'git' && r.filename === gitUrl)
          .sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime())[0]
        if (prev) parentOpt = { parent_session_id: prev.id }
        resp = await createReview({ source_type: 'git', git_url: gitUrl, git_branch: gitBranch || undefined, ...parentOpt, ...incrementalOpt })
      }
      onReviewCreated(resp.id)
    } catch (e: any) {
      setError(e.message || 'Failed to create review')
    } finally {
      setLoading(false)
    }
  }

  const completed = recentReviews.filter(r => r.status === 'completed')
  const orderedReviews = filename
    ? [...completed.filter(r => r.filename === filename), ...completed.filter(r => r.filename !== filename)]
    : completed

  return (
    <div className="page">
      <h2>New Code Review</h2>

      <div className="tabs">
        <button className={`tab ${tab === 'paste' ? 'active' : ''}`} onClick={() => setTab('paste')}>
          Paste Code
        </button>
        <button className={`tab ${tab === 'upload' ? 'active' : ''}`} onClick={() => setTab('upload')}>
          Upload File
        </button>
        <button className={`tab ${tab === 'git' ? 'active' : ''}`} onClick={() => setTab('git')}>
          Git Repository
        </button>
      </div>

      <div className="tab-content">
        {tab === 'paste' && (
          <div className="form-group">
            <div className="form-row">
              <input placeholder="Filename (Required)" value={filename} onChange={e => setFilename(e.target.value)} className="input" />
            </div>
            <textarea placeholder="Paste your code here..." value={code} onChange={e => setCode(e.target.value)} className="textarea code-textarea" rows={20} />
          </div>
        )}

        {tab === 'upload' && (
          <div className="form-group">
            <div className="drop-zone"
              onDragOver={e => e.preventDefault()}
              onDrop={e => { e.preventDefault(); setFile(e.dataTransfer.files[0]) }}
              onClick={() => document.getElementById('file-input')?.click()}>
              {file ? <p>Selected: <strong>{file.name}</strong> ({(file.size / 1024).toFixed(1)} KB)</p> : <p>Drag & drop a file or .zip here, or click to browse</p>}
            </div>
            <input id="file-input" type="file" accept=".py,.java,.go,.cpp,.c,.js,.ts,.zip,.rs,.rb,.php,.swift,.kt,.cs,.sh" style={{ display: 'none' }}
              onChange={e => setFile(e.target.files?.[0] || null)} />
          </div>
        )}

        {tab === 'git' && (
          <div className="form-group">
            <input placeholder="Git Repository URL (e.g. https://github.com/user/repo)" value={gitUrl} onChange={e => setGitUrl(e.target.value)} className="input wide" />
            <input placeholder="Branch (optional, default: main)" value={gitBranch} onChange={e => setGitBranch(e.target.value)} className="input wide" />
          </div>
        )}
      </div>

      {/* Diff-Only toggle (Git only) */}
      {tab === 'git' && (
        <div className="compare-option">
          <label className="compare-checkbox">
            <input type="checkbox" checked={incremental} onChange={e => setIncremental(e.target.checked)} />
            仅审查变更行（Diff Only）
          </label>
        </div>
      )}

      {/* Parent review selector (Paste / Upload only — Git auto-compares) */}
      {tab !== 'git' && completed.length > 0 && (
        <div className="compare-option">
          <label className="compare-checkbox">
            <input type="checkbox" checked={enableCompare} onChange={e => setEnableCompare(e.target.checked)} />
            与上次审查对比
          </label>
          {enableCompare && (
            <select className="input wide" value={parentId} onChange={e => setParentId(e.target.value)}>
              <option value="">-- 选择上次审查 --</option>
              {orderedReviews.map(r => (
                <option key={r.id} value={r.id}>
                  {r.filename || 'unknown'} ({new Date(r.created_at).toLocaleDateString()})
                </option>
              ))}
            </select>
          )}
        </div>
      )}

      {error && <div className="error-msg">{error}</div>}

      <button className="btn primary" onClick={handleSubmit} disabled={loading}>
        {loading ? 'Submitting...' : 'Start Code Review'}
      </button>
    </div>
  )
}
