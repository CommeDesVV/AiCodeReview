import { useState } from 'react'

type Platform = 'github' | 'gitee' | 'gitlab'

const configs: Record<Platform, {
  name: string
  webhookUrl: string
  settingsPath: string
  extraNote: string
}> = {
  github: {
    name: 'GitHub',
    webhookUrl: `${window.location.origin}/api/webhook/github`,
    settingsPath: '仓库 Settings → Webhooks → Add webhook',
    extraNote: 'Content type 选 application/json，Events 勾选 "Pull requests"。',
  },
  gitee: {
    name: 'Gitee',
    webhookUrl: `${window.location.origin}/api/webhook/gitee`,
    settingsPath: '仓库 → 管理 → WebHooks → 添加 webhook',
    extraNote: '勾选 PR 相关事件（打开、同步、更新等）。',
  },
  gitlab: {
    name: 'GitLab',
    webhookUrl: `${window.location.origin}/api/webhook/gitlab`,
    settingsPath: '仓库 → Settings → Webhooks → Add webhook',
    extraNote: 'Trigger 勾选 "Merge request events"。',
  },
}

export default function CicdPage() {
  const [platform, setPlatform] = useState<Platform>('github')
  const [copiedToken, setCopiedToken] = useState(false)
  const [copiedUrl, setCopiedUrl] = useState(false)
  const token = localStorage.getItem('review_token') || ''
  const cfg = configs[platform]

  return (
    <div className="page">
      <h2>CI/CD 集成配置</h2>
      <p className="cicd-desc">
        配置 Webhook 后，每次提 PR/MR 自动触发审查，无需复制 YAML 文件。
      </p>

      <div className="cicd-section">
        <h3>选择代码托管平台</h3>
        <div style={{ display: 'flex', gap: 8 }}>
          {(Object.keys(configs) as Platform[]).map(p => (
            <button key={p} className={`btn small ${platform === p ? 'primary' : 'secondary'}`}
              onClick={() => setPlatform(p)}>{configs[p].name}</button>
          ))}
        </div>
      </div>

      <div className="cicd-section">
        <h3>步骤 1：复制 API Token</h3>
        <p>用于 Webhook 验证身份。LLM 费用走平台。</p>
        <div className="cicd-token-row">
          <input className="input cicd-token-input" value={token} readOnly
            onClick={e => (e.target as HTMLInputElement).select()} />
          <button className="btn primary" onClick={() => {
            navigator.clipboard.writeText(token)
            setCopiedToken(true)
            setTimeout(() => setCopiedToken(false), 2000)
          }}>{copiedToken ? '已复制' : '复制 Token'}</button>
        </div>
      </div>

      <div className="cicd-section">
        <h3>步骤 2：复制 Webhook URL</h3>
        <div className="cicd-token-row">
          <input className="input cicd-token-input" value={cfg.webhookUrl} readOnly
            onClick={e => (e.target as HTMLInputElement).select()} />
          <button className="btn primary" onClick={() => {
            navigator.clipboard.writeText(cfg.webhookUrl)
            setCopiedUrl(true)
            setTimeout(() => setCopiedUrl(false), 2000)
          }}>{copiedUrl ? '已复制' : '复制 URL'}</button>
        </div>
      </div>

      <div className="cicd-section">
        <h3>步骤 3：在 {cfg.name} 配置 Webhook</h3>
        <p>进入 {cfg.settingsPath}：</p>
        <table className="cicd-table">
          <thead><tr><th>字段</th><th>值</th></tr></thead>
          <tbody>
            <tr><td>URL</td><td><code>{cfg.webhookUrl}</code></td></tr>
            <tr><td>Secret / 密码</td><td>步骤 1 的 Token</td></tr>
          </tbody>
        </table>
        <p style={{ marginTop: 8, color: '#94a3b8', fontSize: 14 }}>{cfg.extraNote}</p>
      </div>

      <div className="cicd-section">
        <h3>步骤 4：提交 PR/MR 测试</h3>
        <p>提一个 PR/MR，{cfg.name} 会自动通知我们平台审查。</p>
      </div>
    </div>
  )
}
