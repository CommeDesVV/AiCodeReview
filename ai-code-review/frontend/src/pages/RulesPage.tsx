import { useEffect, useState } from 'react'
import { RuleItem, listRules, createRule, updateRule, deleteRule } from '../api/client'
import { IgnoredRuleItem, listIgnoredRules, createIgnoredRule, updateIgnoredRule, deleteIgnoredRule } from '../api/client'

const RULE_TYPES = ['Bug', 'Vulnerability', 'Code Smell']
const LANGUAGES = ['Python', 'JavaScript', 'TypeScript', 'Java', 'Go', 'C++']
const SEVERITIES = ['严重', '一般', '建议']

export default function RulesPage() {
  const [tab, setTab] = useState<'rules' | 'whitelist'>('rules')
  const [rules, setRules] = useState<RuleItem[]>([])
  const [ignored, setIgnored] = useState<IgnoredRuleItem[]>([])
  const [loading, setLoading] = useState(true)
  const [editing, setEditing] = useState<string | null>(null)
  const [filterSev, setFilterSev] = useState('')
  const [filterType, setFilterType] = useState('')
  const [filterSrc, setFilterSrc] = useState('')
  const [searchText, setSearchText] = useState('')
  const [page, setPage] = useState(0)
  const PAGE_SIZE = 10
  const [form, setForm] = useState({ language:'Python', rule_type:'Bug', severity:'一般', title:'', description:'', enabled:true })

  const load = async () => {
    setLoading(true)
    try { setRules(await listRules()); setIgnored(await listIgnoredRules()) } catch {}
    setLoading(false)
  }
  useEffect(() => { load() }, [])

  // ─── 规则 CRUD ──────────────────────────────
  const handleNewRule = () => { setEditing('new'); setForm({ language:'Python', rule_type:'Bug', severity:'一般', title:'', description:'', enabled:true }) }
  const handleEditRule = (r: RuleItem) => { setEditing(r.id); setForm({ language:r.language, rule_type:r.rule_type, severity:r.severity, title:r.title, description:r.description||'', enabled:r.enabled }) }
  const handleSaveRule = async () => {
    if (!form.title.trim()) return
    try { if (editing === 'new') await createRule(form); else if (editing) await updateRule(editing, form); setEditing(null); load() } catch {}
  }
  const handleDeleteRule = async (id:string) => { if (confirm('确定删除？')) { await deleteRule(id); load() } }

  // ─── 白名单 CRUD ──────────────────────────
  const [wlForm, setWlForm] = useState({ rule_name:'', rule_type:'Bug', pattern:'' })
  const [wlEditing, setWlEditing] = useState<string | null>(null)
  const handleNewWl = () => { setWlEditing('new'); setWlForm({ rule_name:'', rule_type:'Bug', pattern:'' }) }
  const handleEditWl = (r: IgnoredRuleItem) => { setWlEditing(r.id); setWlForm({ rule_name:r.rule_name, rule_type:r.rule_type, pattern:r.pattern }) }
  const handleSaveWl = async () => {
    if (!wlForm.rule_name.trim() || !wlForm.pattern.trim()) return
    try { if (wlEditing === 'new') await createIgnoredRule(wlForm); else if (wlEditing) await updateIgnoredRule(wlEditing, wlForm); setWlEditing(null); load() } catch {}
  }
  const handleDeleteWl = async (id:string) => { if (confirm('确定删除？')) { await deleteIgnoredRule(id); load() } }
  const handleToggleWl = async (r: IgnoredRuleItem) => { await updateIgnoredRule(r.id, { enabled:!r.enabled }); load() }

  const filtered = rules.filter(r => {
    if (searchText && !r.title.toLowerCase().includes(searchText.toLowerCase())) return false
    if (filterSev && r.severity !== filterSev) return false
    if (filterType && r.rule_type !== filterType) return false
    if (filterSrc && r.source !== filterSrc) return false
    return true
  })
  const totalPages = Math.ceil(filtered.length / PAGE_SIZE)
  const paged = filtered.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE)

  if (loading) return <div className="page"><div className="loading">加载中...</div></div>

  return (<div className="page">
    <div className="history-header-bar"><h2>规则管理</h2></div>

    <div className="tabs" style={{marginBottom:16}}>
      <button className={`tab ${tab==='rules'?'active':''}`} onClick={() => setTab('rules')}>审查规则</button>
      <button className={`tab ${tab==='whitelist'?'active':''}`} onClick={() => setTab('whitelist')}>白名单</button>
    </div>

    {/* ══════ 审查规则 ══════ */}
    {tab === 'rules' && (<>
      <div className="rule-filters">
        <input className="input" placeholder="搜索规则..." value={searchText} onChange={e=>setSearchText(e.target.value)} style={{width:160}} />
        <select className="input" value={filterType} onChange={e=>setFilterType(e.target.value)}><option value="">全部类型</option>{RULE_TYPES.map(t=><option key={t}>{t}</option>)}</select>
        <select className="input" value={filterSev} onChange={e=>setFilterSev(e.target.value)}><option value="">全部级别</option>{SEVERITIES.map(s=><option key={s}>{s}</option>)}</select>
        <select className="input" value={filterSrc} onChange={e=>setFilterSrc(e.target.value)}><option value="">全部来源</option><option value="builtin">内置</option><option value="custom">自定义</option></select>
        <span className="rule-filter-count">{filtered.length} / {rules.length}</span>
        <button className="btn primary" onClick={handleNewRule} style={{marginLeft:'auto'}}>+ 新增</button>
      </div>

      {editing && editing !== 'new' && rules.find(r=>r.id===editing)?.source==='builtin' && (
        <div className="rule-form"><p style={{color:'#94a3b8',fontSize:13}}>内置规则不可编辑，可在列表中启用/禁用。</p>
        <button className="btn secondary" onClick={()=>setEditing(null)}>关闭</button></div>
      )}
      {editing === 'new' && (
        <div className="rule-form" style={{marginBottom:16}}>
          <div className="rule-form-row">
            <select className="input" value={form.language} onChange={e=>setForm({...form,language:e.target.value})}>{LANGUAGES.map(l=><option key={l}>{l}</option>)}</select>
            <select className="input" value={form.rule_type} onChange={e=>setForm({...form,rule_type:e.target.value})}>{RULE_TYPES.map(t=><option key={t}>{t}</option>)}</select>
            <select className="input" value={form.severity} onChange={e=>setForm({...form,severity:e.target.value})}>{SEVERITIES.map(s=><option key={s}>{s}</option>)}</select>
            <button className={`btn small ${form.enabled?'secondary':'primary'}`} onClick={()=>setForm({...form,enabled:!form.enabled})}>{form.enabled?'启用':'禁用'}</button>
          </div>
          <input className="input wide" placeholder="规则标题" value={form.title} onChange={e=>setForm({...form,title:e.target.value})} />
          <textarea className="input wide rule-desc" placeholder="规则描述（可选）" value={form.description} onChange={e=>setForm({...form,description:e.target.value})} rows={2} />
          <div className="rule-form-actions" style={{marginTop:8}}>
            <button className="btn primary" onClick={handleSaveRule}>保存</button>
            <button className="btn secondary" onClick={()=>setEditing(null)}>取消</button>
          </div>
        </div>
      )}

      <table className="admin-table">
        <thead><tr><th>规则</th><th>类型</th><th>严重级别</th><th>来源</th><th>状态</th><th>操作</th></tr></thead>
        <tbody>
          {paged.map(r => (
            <tr key={r.id} className={!r.enabled?'disabled':''}>
              <td><div className="rule-title-cell">{r.title}</div><div className="rule-desc-cell">{r.description}</div></td>
              <td><span className={`rule-type ${r.rule_type.toLowerCase()}`}>{r.rule_type}</span></td>
              <td><span className={`rule-severity ${r.severity==='严重'?'critical':r.severity==='一般'?'high':'medium'}`}>{r.severity}</span></td>
              <td><span className="rule-badge">{r.source==='builtin'?'内置':'自定义'}</span></td>
              <td>{r.enabled?'启用':'禁用'}</td>
              <td className="admin-actions">
                {r.source !== 'builtin' && (<><button className="btn secondary small" onClick={()=>handleEditRule(r)}>编辑</button><button className="btn reject small" onClick={()=>handleDeleteRule(r.id)}>删除</button></>)}
                {r.source === 'builtin' && (
                  <button className="btn secondary small" onClick={()=>updateRule(r.id,{language:r.language,rule_type:r.rule_type,severity:r.severity,title:r.title,description:r.description||'',enabled:!r.enabled}).then(()=>load())}>{r.enabled?'禁用':'启用'}</button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {totalPages > 1 && (
        <div className="history-pagination">
          <button className="btn secondary small" disabled={page === 0} onClick={() => setPage(p => p - 1)}>上一页</button>
          <span className="history-page-info">{page + 1} / {totalPages}</span>
          <button className="btn secondary small" disabled={page >= totalPages - 1} onClick={() => setPage(p => p + 1)}>下一页</button>
        </div>
      )}
    </>)}

    {/* ══════ 白名单 ══════ */}
    {tab === 'whitelist' && (<>
      <p style={{color:'#94a3b8',fontSize:13,marginBottom:12}}>
        匹配以下规则的问题会被自动忽略。支持关键词匹配（直接写文字即可）。
      </p>
      <div className="rule-form-row" style={{marginBottom:12}}>
        <button className="btn primary" onClick={handleNewWl}>+ 新增白名单</button>
      </div>

      {wlEditing && (
        <div className="rule-form" style={{marginBottom:16}}>
          <div className="rule-form-row">
            <input className="input" placeholder="规则名称" value={wlForm.rule_name} onChange={e=>setWlForm({...wlForm,rule_name:e.target.value})} />
            <select className="input" value={wlForm.rule_type} onChange={e=>setWlForm({...wlForm,rule_type:e.target.value})}>{RULE_TYPES.map(t=><option key={t}>{t}</option>)}</select>
          </div>
          <input className="input wide" placeholder="匹配关键词，如：缺少文档字符串" value={wlForm.pattern} onChange={e=>setWlForm({...wlForm,pattern:e.target.value})} />
          <div className="rule-form-actions" style={{marginTop:8}}>
            <button className="btn primary" onClick={handleSaveWl}>保存</button>
            <button className="btn secondary" onClick={()=>setWlEditing(null)}>取消</button>
          </div>
        </div>
      )}

      <table className="admin-table">
        <thead><tr><th>名称</th><th>类型</th><th>匹配关键词</th><th>状态</th><th>操作</th></tr></thead>
        <tbody>
          {ignored.map(r => (
            <tr key={r.id} className={!r.enabled?'disabled':''}>
              <td>{r.rule_name}</td>
              <td><span className={`rule-type ${r.rule_type.toLowerCase()}`}>{r.rule_type}</span></td>
              <td style={{fontSize:13}}>{r.pattern}</td>
              <td><button className={`btn small ${r.enabled?'secondary':'primary'}`} onClick={()=>handleToggleWl(r)}>{r.enabled?'启用':'禁用'}</button></td>
              <td className="admin-actions">
                <button className="btn secondary small" onClick={()=>handleEditWl(r)}>编辑</button>
                <button className="btn reject small" onClick={()=>handleDeleteWl(r.id)}>删除</button>
              </td>
            </tr>
          ))}
          {ignored.length === 0 && <tr><td colSpan={5} style={{color:'#64748b',textAlign:'center',padding:20}}>暂无白名单规则</td></tr>}
        </tbody>
      </table>
    </>)}
  </div>)
}
