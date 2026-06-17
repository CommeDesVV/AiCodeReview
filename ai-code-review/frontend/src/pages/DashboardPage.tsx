import { useEffect, useState } from 'react'
import { LineChart, Line, BarChart, Bar, PieChart, Pie, Cell, XAxis, YAxis, Tooltip, CartesianGrid } from 'recharts'
import { getStatsOverview, getStatsTrend, getStatsFindings, getStatsSources, listReviewUsers } from '../api/client'
import type { StatsOverview, TrendPoint, FindingsDist, SourcesDist } from '../api/client'

const COLORS = ['#3b82f6', '#ef4444', '#22c55e', '#f59e0b', '#8b5cf6', '#ec4899', '#14b8a6']
const SEV_COLORS: Record<string,string> = {'严重':'#ef4444','一般':'#f59e0b','建议':'#3b82f6'}

function ChartBox({title,children}:{title:string;children:React.ReactNode}) {
  return <div className="chart-box"><h3>{title}</h3><div className="chart-inner">{children}</div></div>
}

export default function DashboardPage() {
  const [ov,setOv]=useState<StatsOverview|null>(null);const [tr,setTr]=useState<TrendPoint[]>([])
  const [fd,setFd]=useState<FindingsDist|null>(null);const [sr,setSr]=useState<SourcesDist|null>(null)
  const [days,setDays]=useState(7);const [users,setUsers]=useState<{id:string;username:string;role:string}[]>([]);const [uid,setUid]=useState('');const [uSearch,setUSearch]=useState('');const [myId,setMyId]=useState('')
  const fa=(userId?:string)=>{getStatsOverview(userId).then(setOv);getStatsTrend(days,userId).then(r=>setTr(r));getStatsFindings(userId).then(setFd);getStatsSources(userId).then(setSr)}
  useEffect(()=>{listReviewUsers().then(r=>{setUsers(r.users);setMyId(r.current_user_id);setUid(r.current_user_id);fa(r.current_user_id)}).catch(()=>fa())},[])
  useEffect(()=>{if(users.length>0)fa(uid||undefined)},[days])

  const W = 420, H = 200

  return(<div className="page">
    <div className="history-header-bar"><h2>Dashboard</h2>
      <div style={{display:'flex',gap:8}}>
        {users.length > 0 && (
          <div className="user-search-wrap">
            <input className="input" placeholder="搜索用户..." value={uSearch} onChange={e => setUSearch(e.target.value)} style={{width:160}} />
            {uSearch.length > 0 && (
              <div className="user-search-dropdown">
                {users.filter(u => u.username.toLowerCase().includes(uSearch.toLowerCase())).map(u => (
                  <div key={u.id} className={`user-search-item ${uid === u.id ? 'active' : ''}`} onClick={() => { setUSearch(''); setUid(u.id); fa(u.id) }}>
                    {u.username} <span className="user-search-role">({u.role})</span>
                  </div>
                ))}
                {users.filter(u => u.username.toLowerCase().includes(uSearch.toLowerCase())).length === 0 && (
                  <div className="user-search-item disabled">无匹配用户</div>
                )}
              </div>
            )}
          </div>
        )}
        {uid && uid !== myId && <button className="btn secondary small" onClick={() => { setUSearch(''); setUid(myId); fa(myId) }}>回到自己</button>}
        <select className="input" style={{width:120}} value={days} onChange={e=>setDays(Number(e.target.value))}><option value={7}>7 days</option><option value={15}>15 days</option><option value={30}>30 days</option></select>
      </div>
    </div>
    {ov&&<div className="summary-cards">
      <div className="card"><div className="card-value">{ov.total_reviews}</div><div className="card-label">Reviews</div></div>
      <div className="card"><div className="card-value">{ov.total_findings}</div><div className="card-label">Findings</div></div>
      <div className="card"><div className="card-value">{ov.avg_score}/10</div><div className="card-label">Avg Score</div></div>
      <div className="card"><div className="card-value">${ov.total_cost.toFixed(4)}</div><div className="card-label">Cost</div></div>
    </div>}
    <div className="chart-row">
      <ChartBox title="Score Trend"><LineChart width={W} height={H} data={tr}>
        <CartesianGrid strokeDasharray="3 3" stroke="#334155"/><XAxis dataKey="date" tick={{fontSize:10,fill:'#94a3b8'}}/><YAxis domain={[0,10]} tick={{fontSize:10,fill:'#94a3b8'}} width={30}/>
        <Tooltip cursor={false} contentStyle={{background:'#1e293b',border:'1px solid #334155',borderRadius:8}}/>
        <Line type="monotone" dataKey="avg_score" stroke="#3b82f6" strokeWidth={2} dot={false} isAnimationActive={false}/>
      </LineChart></ChartBox>
      <ChartBox title="Reviews per Day"><BarChart width={W} height={H} data={tr}>
        <CartesianGrid strokeDasharray="3 3" stroke="#334155"/><XAxis dataKey="date" tick={{fontSize:10,fill:'#94a3b8'}}/><YAxis tick={{fontSize:10,fill:'#94a3b8'}} width={30}/>
        <Tooltip cursor={false} contentStyle={{background:'#1e293b',border:'1px solid #334155',borderRadius:8}}/>
        <Bar dataKey="reviews" fill="#3b82f6" isAnimationActive={false} activeBar={false}/>
      </BarChart></ChartBox>
    </div>
    <div className="chart-row">
      <ChartBox title="Severity"><PieChart width={W} height={H}><Pie data={fd?.by_severity} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={70} isAnimationActive={false} label={({name,percent})=>`${name} ${((percent??0)*100).toFixed(0)}%`}>
        {fd?.by_severity.map((e,i)=><Cell key={i} fill={SEV_COLORS[e.name]||COLORS[i%COLORS.length]}/>)}
      </Pie><Tooltip cursor={false}/></PieChart></ChartBox>
      <ChartBox title="Category"><BarChart width={W} height={H} data={fd?.by_category} layout="vertical" margin={{left:20}}>
        <CartesianGrid strokeDasharray="3 3" stroke="#334155"/><XAxis type="number" tick={{fontSize:10,fill:'#94a3b8'}}/><YAxis type="category" dataKey="name" width={120} tick={{fontSize:10,fill:'#94a3b8'}}/>
        <Tooltip cursor={false} contentStyle={{background:'#1e293b',border:'1px solid #334155',borderRadius:8}}/>
        <Bar dataKey="value" fill="#8b5cf6" isAnimationActive={false} activeBar={false}/>
      </BarChart></ChartBox>
    </div>
    <div className="chart-row">
      <ChartBox title="Sources"><PieChart width={W} height={H}><Pie data={sr?.by_source} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={70} isAnimationActive={false} label={({name,percent})=>`${name} ${((percent??0)*100).toFixed(0)}%`}>
        {sr?.by_source.map((e,i)=><Cell key={i} fill={COLORS[i%COLORS.length]}/>)}
      </Pie><Tooltip cursor={false}/></PieChart></ChartBox>
      <ChartBox title="Findings per File"><BarChart width={W} height={H} data={tr.map(t=>({...t,rate:t.files>0?+(t.findings/t.files).toFixed(2):0}))}>
        <CartesianGrid strokeDasharray="3 3" stroke="#334155"/><XAxis dataKey="date" tick={{fontSize:10,fill:'#94a3b8'}}/><YAxis tick={{fontSize:10,fill:'#94a3b8'}} width={30}/>
        <Tooltip cursor={false} contentStyle={{background:'#1e293b',border:'1px solid #334155',borderRadius:8}}/>
        <Bar dataKey="rate" fill="#8b5cf6" isAnimationActive={false} activeBar={false}/>
      </BarChart></ChartBox>
    </div>
  </div>)
}