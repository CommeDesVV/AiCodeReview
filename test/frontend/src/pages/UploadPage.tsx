import { useState } from 'react'
import { createReview, uploadFile } from '../api/client'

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
  const [language, setLanguage] = useState('')
  const [filename, setFilename] = useState('')

  // Git
  const [gitUrl, setGitUrl] = useState('')
  const [gitBranch, setGitBranch] = useState('')

  // Upload
  const [file, setFile] = useState<File | null>(null)

  const handleSubmit = async () => {
    setLoading(true)
    setError('')
    try {
      let resp
      if (tab === 'paste') {
        if (!code.trim()) { setError('Please paste some code'); setLoading(false); return }
        resp = await createReview({
          source_type: 'paste',
          content: code,
          language: language || undefined,
          filename: filename || undefined,
        })
      } else if (tab === 'upload') {
        if (!file) { setError('Please select a file'); setLoading(false); return }
        resp = await uploadFile(file)
      } else {
        if (!gitUrl.trim()) { setError('Please enter a Git URL'); setLoading(false); return }
        resp = await createReview({
          source_type: 'git',
          git_url: gitUrl,
          git_branch: gitBranch || undefined,
        })
      }
      onReviewCreated(resp.id)
    } catch (e: any) {
      setError(e.message || 'Failed to create review')
    } finally {
      setLoading(false)
    }
  }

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
              <input
                placeholder="Filename (optional)"
                value={filename}
                onChange={e => setFilename(e.target.value)}
                className="input"
              />
              <input
                placeholder="Language (optional, auto-detected)"
                value={language}
                onChange={e => setLanguage(e.target.value)}
                className="input"
              />
            </div>
            <textarea
              placeholder="Paste your code here..."
              value={code}
              onChange={e => setCode(e.target.value)}
              className="textarea code-textarea"
              rows={20}
            />
          </div>
        )}

        {tab === 'upload' && (
          <div className="form-group">
            <div
              className="drop-zone"
              onDragOver={e => e.preventDefault()}
              onDrop={e => {
                e.preventDefault()
                setFile(e.dataTransfer.files[0])
              }}
              onClick={() => document.getElementById('file-input')?.click()}
            >
              {file ? (
                <p>Selected: <strong>{file.name}</strong> ({(file.size / 1024).toFixed(1)} KB)</p>
              ) : (
                <p>Drag & drop a file or .zip here, or click to browse</p>
              )}
            </div>
            <input
              id="file-input"
              type="file"
              accept=".py,.java,.go,.cpp,.c,.js,.ts,.zip,.rs,.rb,.php,.swift,.kt,.cs,.sh"
              style={{ display: 'none' }}
              onChange={e => setFile(e.target.files?.[0] || null)}
            />
          </div>
        )}

        {tab === 'git' && (
          <div className="form-group">
            <input
              placeholder="Git Repository URL (e.g. https://github.com/user/repo)"
              value={gitUrl}
              onChange={e => setGitUrl(e.target.value)}
              className="input wide"
            />
            <input
              placeholder="Branch (optional, default: main)"
              value={gitBranch}
              onChange={e => setGitBranch(e.target.value)}
              className="input wide"
            />
          </div>
        )}
      </div>

      {error && <div className="error-msg">{error}</div>}

      <button className="btn primary" onClick={handleSubmit} disabled={loading}>
        {loading ? 'Submitting...' : 'Start Code Review'}
      </button>
    </div>
  )
}
