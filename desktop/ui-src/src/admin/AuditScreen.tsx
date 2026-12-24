import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { useLocation, useNavigate } from 'react-router-dom'
import { errMessage } from './context'

export function AuditScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  const { notify } = useAdmin()
  const navigate = useNavigate()

  const [entries, setEntries] = useState<any[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    async function load() {
      try {
        const result = await run('list_audit', 100)
        if (result.ok) setEntries(result.entries || [])
      } catch (e: any) {
        notify('error', errMessage(e))
      } finally {
        setLoading(false)
      }
    }
    load()
    const id = setInterval(load, 30000)
    return () => clearInterval(id)
  }, [run])

  if (loading) return <div className="p-4 text-center">Chargement des journaux d'audit...</div>

  return (
    <div className="bg-[var(--bg-elevated)] rounded-lg p-6">
      <h2 className="text-xl font-bold mb-4">Journal d'audit</h2>
      <p className="text-sm mb-4">Les entrées d'audit enregistrent les actions administratives.</p>

      <div className="overflow-x-auto rounded-lg border border-[var(--border-subtle)]">
        <table className="min-w-full">
          <thead>
            <tr className="border-b border-[var(--border-subtle)]">
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">ID</th>
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">Acteur</th>
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">Action</th>
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">Cible</th>
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">Résultat</th>
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">Date</th>
            </tr>
          </thead>
          <tbody>
            {entries.map((e: any) => (
              <tr key={e.id} className="border-b border-[var(--border-subtle)] hover:bg-[var(--bg-surface)]">
                <td className="p-3">{e.id}</td>
                <td className="p-3">{e.actor_username || '—'}</td>
                <td className="p-3">{e.action}</td>
                <td className="p-3">{e.target || '—'}</td>
                <td className="p-3">{e.result || '—'}</td>
                <td className="p-3">{e.created_at ? new Date(e.created_at).toLocaleString() : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {entries.length === 0 && <p className="mt-4 text-sm text-[var(--text-muted)]">Aucune entrée d'audit.</p>}
    </div>
  )
}