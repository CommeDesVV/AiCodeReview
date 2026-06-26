import { useEffect, useState } from 'react'
import { createReview, uploadFile, listReviews, listModels, uploadContextFiles, getGitTree, ocrReview, ReviewListItem, ModelPreset, ContextFileResult } from '../api/client'

type Tab = 'paste' | 'upload' | 'git' | 'ocr'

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

  // Git directory browser
  const [gitFiles, setGitFiles] = useState<string[]>([])
  const [selectedPaths, setSelectedPaths] = useState<Set<string>>(new Set())
  const [loadingTree, setLoadingTree] = useState(false)

  // OCR workspace
  const [ocrRepoPath, setOcrRepoPath] = useState('')
  const [ocrCommit, setOcrCommit] = useState('')
  const [ocrFromRef, setOcrFromRef] = useState('')
  const [ocrToRef, setOcrToRef] = useState('')
  const [ocrMode, setOcrMode] = useState<'workspace' | 'commit' | 'branch'>('workspace')

  const fetchGitTree = async () => {
    if (!gitUrl.trim()) return
    setLoadingTree(true)
    setError('')
    try {
      const result = await getGitTree(gitUrl.trim(), gitBranch || undefined)
      setGitFiles(result.files)
      setSelectedPaths(new Set(result.files))
    } catch (e: any) {
      setError(e.message || 'Failed to list repository files')
    } finally {
      setLoadingTree(false)
    }
  }

  const togglePath = (path: string) => {
    setSelectedPaths(prev => {
      const next = new Set(prev)
      if (next.has(path)) next.delete(path)
      else next.add(path)
      return next
    })
  }

  const selectAllFiles = () => setSelectedPaths(new Set(gitFiles))
  const deselectAllFiles = () => setSelectedPaths(new Set())
  const isAllSelected = gitFiles.length > 0 && selectedPaths.size === gitFiles.length

  // Upload
  const [file, setFile] = useState<File | null>(null)

  // Full scan (unchecked = incremental diff only, checked = walk all files)
  const [fullScan, setFullScan] = useState(false)

  // Problem description
  const [description, setDescription] = useState('')

  // Model selector
  const [modelPresets, setModelPresets] = useState<ModelPreset[]>([])
  const [selectedModel, setSelectedModel] = useState('')

  // Context file attachments
  const [contextFiles, setContextFiles] = useState<ContextFileResult[]>([])
  const [uploadingCtx, setUploadingCtx] = useState(false)

  const handleContextFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files
    if (!files || files.length === 0) return
    setUploadingCtx(true)
    try {
      const result = await uploadContextFiles(Array.from(files))
      setContextFiles(prev => [...prev, ...result.file_ids])
    } catch (err: any) {
      setError('Context file upload failed: ' + err.message)
    } finally {
      setUploadingCtx(false)
      e.target.value = '' // reset input
    }
  }

  const removeContextFile = (fileId: string) => {
    setContextFiles(prev => prev.filter(f => f.file_id !== fileId))
  }

  // Parent review
  const [enableCompare, setEnableCompare] = useState(false)
  const [recentReviews, setRecentReviews] = useState<ReviewListItem[]>([])
  const [parentId, setParentId] = useState('')

  useEffect(() => {
    listReviews(0, 20).then(r => setRecentReviews(r.items)).catch(() => {})
    listModels().then(r => { setModelPresets(r.models); setSelectedModel('') }).catch(() => {})
  }, [])

  const handleSubmit = async () => {
    setLoading(true)
    setError('')
    try {
      const extras: Record<string, any> = {}
      if (description) extras.description = description
      if (selectedModel) extras.model_preset = selectedModel
      if (contextFiles.length > 0) extras.context_file_ids = contextFiles.map(f => f.file_id)
      if (tab === 'git' && gitFiles.length > 0) extras.selected_paths = Array.from(selectedPaths)

      let parentOpt: Record<string, string> = {}
      // Default: incremental (diff only). Check "full scan" → walks all files.
      const opts = fullScan ? { incremental: false } : { incremental: true }
      let resp
      if (tab === 'paste') {
        if (!code.trim()) { setError('Please paste some code'); setLoading(false); return }
        if (!filename.trim()) { setError('Filename is required'); setLoading(false); return }
        if (enableCompare && parentId) parentOpt = { parent_session_id: parentId }
        resp = await createReview({ source_type: 'paste', content: code, filename: filename || undefined, ...parentOpt, ...extras })
      } else if (tab === 'upload') {
        if (!file) { setError('Please select a file'); setLoading(false); return }
        const pid = enableCompare && parentId ? parentId : undefined
        resp = await uploadFile(file, pid, description, selectedModel)
      } else if (tab === 'git') {
        if (!gitUrl.trim()) { setError('Please enter a Git URL'); setLoading(false); return }
        // Auto-compare: find last completed git review for the same repo
        const prev = recentReviews
          .filter(r => r.status === 'completed' && r.source_type === 'git' && r.filename === gitUrl)
          .sort((a, b) => new Date(b.created_at + 'Z').getTime() - new Date(a.created_at + 'Z').getTime())[0]
        if (prev) parentOpt = { parent_session_id: prev.id }
        resp = await createReview({ source_type: 'git', git_url: gitUrl, git_branch: gitBranch || undefined, ...parentOpt, ...opts, ...extras })
      } else {
        // OCR workspace
        if (!ocrRepoPath.trim()) { setError('Please enter a repository path'); setLoading(false); return }
        resp = await ocrReview({
          repo_path: ocrRepoPath,
          commit_hash: ocrCommit || undefined,
          from_ref: ocrFromRef || undefined,
          to_ref: ocrToRef || undefined,
        })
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
        <button className={`tab ${tab === 'ocr' ? 'active' : ''}`} onClick={() => setTab('ocr')}>
          OCR (Local)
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
            <div style={{ display: 'flex', gap: 8 }}>
              <input placeholder="Branch (optional, default: main)" value={gitBranch} onChange={e => setGitBranch(e.target.value)} className="input" />
              <button className="btn secondary" onClick={fetchGitTree} disabled={loadingTree || !gitUrl.trim()}
                style={{ whiteSpace: 'nowrap', padding: '8px 16px' }}>
                {loadingTree ? '读取中...' : '📂 浏览目录'}
              </button>
            </div>

            {gitFiles.length > 0 && (
              <div className="git-file-browser">
                <div className="git-file-browser-header">
                  <span className="git-file-count">共 {gitFiles.length} 个文件</span>
                  <button className="btn secondary small" onClick={isAllSelected ? deselectAllFiles : selectAllFiles}>
                    {isAllSelected ? '取消全选' : '全选'}
                  </button>
                  <span className="git-file-selected">{selectedPaths.size} 个已选</span>
                </div>
                <div className="git-file-list">
                  {gitFiles.map(path => (
                    <div key={path} className={`git-file-item ${selectedPaths.has(path) ? 'selected' : ''}`}
                      onClick={() => togglePath(path)}>
                      <input type="checkbox" checked={selectedPaths.has(path)} readOnly />
                      <span className="git-file-path">{path}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {tab === 'ocr' && (
          <div className="form-group">
            <input placeholder="本地仓库路径 (e.g. D:/my-project)" value={ocrRepoPath} onChange={e => setOcrRepoPath(e.target.value)} className="input wide" />
            <div className="ocr-mode-selector" style={{ display: 'flex', gap: 8, marginTop: 8 }}>
              <button className={`btn small ${ocrMode === 'workspace' ? 'primary' : 'secondary'}`} onClick={() => { setOcrMode('workspace'); setOcrCommit(''); setOcrFromRef(''); setOcrToRef(''); }}>工作区变更</button>
              <button className={`btn small ${ocrMode === 'commit' ? 'primary' : 'secondary'}`} onClick={() => { setOcrMode('commit'); setOcrFromRef(''); setOcrToRef(''); }}>指定 Commit</button>
              <button className={`btn small ${ocrMode === 'branch' ? 'primary' : 'secondary'}`} onClick={() => { setOcrMode('branch'); setOcrCommit(''); }}>分支对比</button>
            </div>
            {ocrMode === 'commit' && (
              <input placeholder="Commit Hash" value={ocrCommit} onChange={e => setOcrCommit(e.target.value)} className="input" style={{ marginTop: 8 }} />
            )}
            {ocrMode === 'branch' && (
              <div style={{ display: 'flex', gap: 8, marginTop: 8 }}>
                <input placeholder="基准分支 (from)" value={ocrFromRef} onChange={e => setOcrFromRef(e.target.value)} className="input" />
                <input placeholder="目标分支 (to)" value={ocrToRef} onChange={e => setOcrToRef(e.target.value)} className="input" />
              </div>
            )}
          </div>
        )}
      </div>

      {/* Full scan toggle (Git only — default is incremental diff like CodeRabbit) */}
      {tab === 'git' && (
        <div className="compare-option">
          <label className="compare-checkbox">
            <input type="checkbox" checked={fullScan} onChange={e => setFullScan(e.target.checked)} />
            审查全部文件（不勾选仅审查变更行）
          </label>
        </div>
      )}

      {/* Parent review selector (Paste / Upload only — Git auto-compares) */}
      {tab !== 'git' && tab !== 'ocr' && completed.length > 0 && (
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
                  {r.filename || 'unknown'} ({new Date(r.created_at + 'Z').toLocaleDateString()})
                </option>
              ))}
            </select>
          )}
        </div>
      )}

      {/* Problem description */}
      <div className="form-group" style={{ marginBottom: 8 }}>
        <textarea
          className="textarea"
          placeholder="问题描述（可选）：描述你想审查的重点，例如「请重点检查登录模块的安全性」"
          value={description}
          onChange={e => setDescription(e.target.value)}
          rows={3}
          style={{ fontSize: 14 }}
        />
      </div>

      {/* Context file attachments */}
      <div className="compare-option" style={{ marginBottom: 16 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <label style={{ fontSize: 13, color: '#94a3b8', cursor: 'pointer' }}>
            📎 上传附件
            <input
              type="file"
              multiple
              onChange={handleContextFileUpload}
              style={{ display: 'none' }}
              disabled={uploadingCtx}
            />
          </label>
          {uploadingCtx && <span style={{ fontSize: 12, color: '#64748b' }}>上传中...</span>}
        </div>
        {contextFiles.length > 0 && (
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 8 }}>
            {contextFiles.map(f => (
              <span key={f.file_id} style={{
                display: 'inline-flex', alignItems: 'center', gap: 4,
                background: '#1e3a5f', color: '#93c5fd', fontSize: 12,
                padding: '3px 8px', borderRadius: 4,
              }}>
                {f.filename} ({(f.size / 1024).toFixed(1)}KB)
                <span onClick={() => removeContextFile(f.file_id)}
                  style={{ cursor: 'pointer', marginLeft: 2, color: '#fca5a5' }}>✕</span>
              </span>
            ))}
          </div>
        )}
      </div>

      {/* Model selector */}
      {modelPresets.length > 0 && (
        <div className="compare-option" style={{ marginBottom: 16 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <label style={{ fontSize: 14, color: '#e2e8f0', whiteSpace: 'nowrap' }}>API 模型：</label>
            <select
              className="input wide"
              value={selectedModel}
              onChange={e => setSelectedModel(e.target.value)}
              style={{ maxWidth: 300 }}
            >
              <option value="">默认（{modelPresets[0]?.name || '服务器配置'}）</option>
              {modelPresets.map(m => (
                <option key={m.id} value={m.id}>{m.name}</option>
              ))}
            </select>
          </div>
        </div>
      )}

      {error && <div className="error-msg">{error}</div>}

      <button className="btn primary" onClick={handleSubmit} disabled={loading}>
        {loading ? 'Submitting...' : 'Start Code Review'}
      </button>
    </div>
  )
}
