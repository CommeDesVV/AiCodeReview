import { useEffect, useState } from 'react'
import { UserRanking, getUserRankings } from '../api/client'

export default function RankingPage() {
  const [rankings, setRankings] = useState<UserRanking[]>([])
  const [days, setDays] = useState(7)
  const [page, setPage] = useState(0)
  const PAGE_SIZE = 10

  useEffect(() => {
    getUserRankings(days).then(setRankings).catch(() => {})
  }, [days])

  const totalPages = Math.ceil(rankings.length / PAGE_SIZE)
  const paged = rankings.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE)

  return (
    <div className="page">
      <div className="history-header-bar">
        <h2>全员 Code Review 排名</h2>
        <select className="input" style={{width:120}} value={days} onChange={e => { setDays(Number(e.target.value)); setPage(0) }}>
          <option value={7}>近 7 天</option>
          <option value={15}>近 15 天</option>
          <option value={30}>近 30 天</option>
        </select>
      </div>

      <table className="admin-table ranking-table">
        <thead><tr>
          <th style={{width:50}}>排名</th>
          <th>用户</th>
          <th style={{width:80}}>平均得分</th>
          <th style={{width:70}}>审查数</th>
          <th style={{width:80}}>严重问题</th>
          <th style={{width:60}}>文件数</th>
          <th style={{width:80}}>7天趋势</th>
        </tr></thead>
        <tbody>
          {paged.map((r, i) => {
            const realIdx = page * PAGE_SIZE + i
            return (
              <tr key={r.user_id}>
                <td className="rank-cell">{realIdx === 0 ? '🥇' : realIdx === 1 ? '🥈' : realIdx === 2 ? '🥉' : `#${realIdx + 1}`}</td>
                <td><strong>{r.username}</strong></td>
                <td className="score-cell">{r.avg_score}</td>
                <td>{r.total_reviews}</td>
                <td><span className="critical-count">{r.critical_findings}</span></td>
                <td>{r.total_files}</td>
                <td className={`trend-cell ${r.trend_7day.length > 1 && r.trend_7day[r.trend_7day.length - 1] >= r.trend_7day[0] ? 'up' : 'down'}`}>
                  {r.trend_7day.length > 1 ? (r.trend_7day[r.trend_7day.length - 1] >= r.trend_7day[0] ? '↑ 上升' : '↓ 下降') : '-'}
                </td>
              </tr>
            )
          })}
          {paged.length === 0 && <tr><td colSpan={7} style={{textAlign:'center',color:'#64748b',padding:20}}>暂无数据</td></tr>}
        </tbody>
      </table>

      {totalPages > 1 && (
        <div className="history-pagination">
          <button className="btn secondary small" disabled={page === 0} onClick={() => setPage(p => p - 1)}>上一页</button>
          <span className="history-page-info">{page + 1} / {totalPages}</span>
          <button className="btn secondary small" disabled={page >= totalPages - 1} onClick={() => setPage(p => p + 1)}>下一页</button>
        </div>
      )}
    </div>
  )
}
