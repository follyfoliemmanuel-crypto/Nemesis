import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { useLocation, useNavigate } from 'react-router-dom'
import { errMessage } from './context'

export function TechnicalLogsScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  const { notify } = useAdmin()
  const navigate = useNavigate()

  const [logs, setLogs] = useState<any[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    async function load() {
      try {
        const result = await run('list_logs')
        if (result.ok) setLogs(result.logs || [])
      } catch (e: any) {
        notify('error', errMessage(e))
      } finally {
        setLoading(false)
      }
    }
    load()
    const id = setInterval(load, 15000)
    return () => clearInterval(id)
  }, [run])

  if (loading) return <div className="p-4 text-center">Chargement des journaux techniques...</div>

  return (
    <div className="bg-[var(--bg-elevated)] rounded-lg p-6">
      <h2 className="text-xl font-bold mb-4">Journaux techniques</h2>
      <div className="overflow-x-auto">
        <table className="min-w-full">
          <thead>
            <tr className="border-b border-[var(--border-subtle)]">
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">Timestamp</th>
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">Niveau</th>
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">Message</th>
            </tr>
          </thead>
          <tbody>
            {logs.map((l: any) => (
              <tr key={l.id} className="border-b border-[var(--border-subtle)] hover:bg-[var(--bg-surface)]">
                <td className="p-3">{l.timestamp ? new Date(l.timestamp).toLocaleString() : '—'}</td>
                <td className="p-3">
                  {l.level ? (
                    <span className={`inline-flex items-center gap-2 rounded px-2 py-0.5 text-sm ${l.level === 'error' ? 'bg-[var(--error)] text-[var(--error)]' : l.level === 'warn' ? 'bg-[var(--warning)] text-[var(--warning)]' : l.level === 'info' ? 'bg-[var(--info)] text-[var(--info)]' : ''}`}>`{l.level}</span>
                  ) : (
                    <span className="inline-flex items-center gap-2 rounded px-2 py-0.5 text-sm text-[var(--text-muted)]">—</span>
                  )}</td>
                <td className="p-3">{l.message || '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}