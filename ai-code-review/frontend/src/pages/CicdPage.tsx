import { useState } from 'react'

type Platform = 'github' | 'gitee' | 'gitlab'

const yamls: Record<Platform, string[]> = {
  github: [
    'name: AI Code Review',
    'on:',
    '  pull_request_target:',
    '    types: [opened, synchronize]',
    'permissions:',
    '  contents: read',
    '  pull-requests: write',
    'jobs:',
    '  code-review:',
    '    runs-on: ubuntu-latest',
    '    steps:',
    '      - name: Call review API',
    '        run: |',
    '          curl -s -X POST "${{ secrets.REVIEW_API_URL }}/review/ci" \\',
    '            -H "Authorization: Bearer ${{ secrets.REVIEW_TOKEN }}" \\',
    '            -H "Content-Type: application/json" \\',
    '            -d \'{',
    '              "git_url": "https://github.com/${{ github.repository }}",',
    '              "from_ref": "origin/${{ github.base_ref }}",',
    '              "to_ref": "${{ github.head_sha }}"',
    '            }\' > /tmp/review-result.json',
  ],
  gitee: [
    'name: AI Code Review',
    'on:',
    '  pull_request:',
    '    types: [opened, synchronize]',
    'jobs:',
    '  code-review:',
    '    runs-on: ubuntu-latest',
    '    steps:',
    '      - uses: actions/checkout@v4',
    '        with:',
    '          fetch-depth: 0',
    '      - name: Call review API',
    '        run: |',
    '          curl -s -X POST "${{ secrets.REVIEW_API_URL }}/review/ci" \\',
    '            -H "Authorization: Bearer ${{ secrets.REVIEW_TOKEN }}" \\',
    '            -H "Content-Type: application/json" \\',
    '            -d \'{',
    '              "git_url": "https://gitee.com/${{ gitee.repository }}",',
    '              "from_ref": "origin/${{ gitee.base_ref }}",',
    '              "to_ref": "${{ gitee.head_sha }}"',
    '            }\' > /tmp/review-result.json',
  ],
  gitlab: [
    'review:',
    '  stage: test',
    '  only:',
    '    - merge_requests',
    '  script:',
    '    - curl -s -X POST "$REVIEW_API_URL/review/ci" \\',
    '        -H "Authorization: Bearer $REVIEW_TOKEN" \\',
    '        -H "Content-Type: application/json" \\',
    '        -d \'{',
    '          "git_url": "$CI_PROJECT_URL",',
    '          "from_ref": "origin/$CI_MERGE_REQUEST_TARGET_BRANCH_NAME",',
    '          "to_ref": "$CI_MERGE_REQUEST_SOURCE_BRANCH_SHA"',
    '        }\' > /tmp/review-result.json',
  ],
}

const platformNames: Record<Platform, string> = {
  github: 'GitHub',
  gitee: 'Gitee',
  gitlab: 'GitLab',
}

const workflowPaths: Record<Platform, string> = {
  github: '.github/workflows/review.yml',
  gitee: '.gitee/workflows/review.yml',
  gitlab: '.gitlab-ci.yml（添加到现有文件）',
}

const secretNotes: Record<Platform, string> = {
  github: '在仓库 Settings → Secrets and variables → Actions 中添加：',
  gitee: '在仓库 Settings → Secrets and variables → Actions 中添加：',
  gitlab: '在仓库 Settings → CI/CD → Variables 中添加：',
}

const secrets: Record<Platform, { name: string; value: string }[]> = {
  github: [
    { name: 'REVIEW_API_URL', value: `${window.location.origin}/api` },
    { name: 'REVIEW_TOKEN', value: '步骤 1 复制的 Token' },
  ],
  gitee: [
    { name: 'REVIEW_API_URL', value: `${window.location.origin}/api` },
    { name: 'REVIEW_TOKEN', value: '步骤 1 复制的 Token' },
  ],
  gitlab: [
    { name: 'REVIEW_API_URL', value: `${window.location.origin}/api` },
    { name: 'REVIEW_TOKEN', value: '步骤 1 复制的 Token' },
  ],
}

export default function CicdPage() {
  const [platform, setPlatform] = useState<Platform>('github')
  const [copied, setCopied] = useState(false)
  const token = localStorage.getItem('review_token') || ''

  const copyToken = () => {
    navigator.clipboard.writeText(token)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  return (
    <div className="page">
      <h2>CI/CD 集成配置</h2>
      <p className="cicd-desc">
        配置后，每次提 PR/MR 会自动触发代码审查，结果直接回写到行内评论。
      </p>

      <div className="cicd-section">
        <h3>步骤 0：选择代码托管平台</h3>
        <div style={{ display: 'flex', gap: 8 }}>
          {(['github', 'gitee', 'gitlab'] as const).map(p => (
            <button key={p} className={`btn small ${platform === p ? 'primary' : 'secondary'}`}
              onClick={() => setPlatform(p)}>{platformNames[p]}</button>
          ))}
        </div>
      </div>

      <div className="cicd-section">
        <h3>步骤 1：复制 API Token（JWT 登录凭证）</h3>
        <p>用于 CI 调用 API 时验证身份。LLM 费用走平台，无需另外配置 API Key。</p>
        <div className="cicd-token-row">
          <input className="input cicd-token-input" value={token} readOnly type="text"
            onClick={e => (e.target as HTMLInputElement).select()} />
          <button className="btn primary" onClick={copyToken}>
            {copied ? '已复制' : '复制 Token'}
          </button>
        </div>
      </div>

      <div className="cicd-section">
        <h3>步骤 2：配置 {platformNames[platform]} Secrets</h3>
        <p>{secretNotes[platform]}</p>
        <table className="cicd-table">
          <thead>
            <tr><th>Secret</th><th>值</th></tr>
          </thead>
          <tbody>
            {secrets[platform].map(s => (
              <tr key={s.name}>
                <td><code>{s.name}</code></td>
                <td>{s.value}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="cicd-section">
        <h3>步骤 3：添加 Workflow 文件</h3>
        <p>在仓库根目录创建 <code>{workflowPaths[platform]}</code>：</p>
        <pre className="cicd-yaml">{yamls[platform].join('\n')}</pre>
      </div>

      <div className="cicd-section">
        <h3>步骤 4：提交 PR/MR 测试</h3>
        <p>提一个 PR/MR，{platformNames[platform]} CI 会自动触发审查。</p>
      </div>
    </div>
  )
}
