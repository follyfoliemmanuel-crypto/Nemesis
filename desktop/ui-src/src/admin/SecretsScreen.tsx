import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { useLocation, useNavigate } from 'react-router-dom'
import { errMessage } from './context'

export function SecretsScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  const { notify } = useAdmin()
  const navigate = useNavigate()

  const [secrets, setSecrets] = useState<any[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    async function load() {
      try {
        const result = await run('list_secrets')
        if (result.ok) setSecrets(result.secrets || [])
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

  if (loading) return <div className="p-4 text-center">Chargement des secrets...</div>

  return (
    <div className="bg-[var(--bg-elevated)] rounded-lg p-6">
      <h2 className="text-xl font-bold mb-4">Secrets</h2>
      <div className="overflow-x-auto">
        <table className="min-w-full">
          <thead>
            <tr className="border-b border-[var(--border-subtle)]">
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">Nom</th>
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">Valeur</th>
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">Type</th>
            </tr>
          </thead>
          <tbody>
            {secrets.map((s: any) => (
              <tr key={s.id} className="border-b border-[var(--border-subtle)] hover:bg-[var(--bg-surface)]">
                <td className="p-3">{s.name}</td>
                <td className="p-3">{s.value || '—'}</td>
                <td className="p-3">{s.type || '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}