import { useEffect, useState } from 'react'
import { AdminUser, adminListUsers, adminUpdateRole, adminDeleteUser } from '../api/client'

export default function AdminPage() {
  const [users, setUsers] = useState<AdminUser[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')

  const load = async () => {
    setLoading(true)
    try {
      const data = await adminListUsers()
      setUsers(data)
    } catch { setError('Failed to load users') }
    setLoading(false)
  }

  useEffect(() => { load() }, [])

  const filtered = users.filter(u => !search || u.username.toLowerCase().includes(search.toLowerCase()))

  const handleRole = async (user: AdminUser) => {
    const newRole = user.role === 'admin' ? 'user' : 'admin'
    try {
      await adminUpdateRole(user.id, newRole)
      await load()
    } catch (e: any) {
      alert(e.message)
    }
  }

  const handleDelete = async (user: AdminUser) => {
    if (!confirm(`Delete user "${user.username}"?`)) return
    try {
      await adminDeleteUser(user.id)
      await load()
    } catch (e: any) {
      alert(e.message)
    }
  }

  if (loading) return <div className="page"><div className="loading">Loading...</div></div>

  return (
    <div className="page">
      <div className="history-header-bar">
        <h2>User Management</h2>
        <input className="input" placeholder="搜索用户..." value={search} onChange={e => setSearch(e.target.value)} style={{width:200}} />
      </div>
      {error && <div className="error-msg">{error}</div>}
      <div className="admin-table-wrap">
        <table className="admin-table">
          <thead>
            <tr>
              <th>Username</th>
              <th>Role</th>
              <th>Created</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map(u => (
              <tr key={u.id}>
                <td>{u.username}</td>
                <td><span className={`role-badge ${u.role}`}>{u.role}</span></td>
                <td className="admin-date">{new Date(u.created_at + 'Z').toLocaleDateString()}</td>
                <td className="admin-actions">
                  <button className="btn secondary small" onClick={() => handleRole(u)}>
                    Make {u.role === 'admin' ? 'User' : 'Admin'}
                  </button>
                  <button className="btn reject small" onClick={() => handleDelete(u)}>
                    Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
