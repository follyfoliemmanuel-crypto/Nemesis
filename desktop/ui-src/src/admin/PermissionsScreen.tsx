import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { useLocation, useNavigate } from 'react-router-dom'
import { errMessage } from './context'

export function PermissionsScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  const { notify } = useAdmin()
  const navigate = useNavigate()

  const [capabilities, setCapabilities] = useState<{ id: string; label: string; description: string; default: string; locked: boolean }[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    async function load() {
      try {
        const result = await run('list_permissions')
        if (result.ok) setCapabilities(result.capabilities || [])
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

  if (loading) return <div className="p-4 text-center">Chargement des permissions...</div>

  return (
    <div className="bg-[var(--bg-elevated)] rounded-lg p-6">
      <h2 className="text-xl font-bold mb-4">Permissions</h2>
      <div className="overflow-x-auto">
        <table className="min-w-full">
          <thead>
            <tr className="border-b border-[var(--border-subtle)]">
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">ID</th>
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">Libellé</th>
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">Description</th>
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">Valeur par défaut</th>
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">Verrouillé</th>
            </tr>
          </thead>
          <tbody>
            {capabilities.map((c: any) => (
              <tr key={c.id} className="border-b border-[var(--border-subtle)] hover:bg-[var(--bg-surface)]">
                <td className="p-3">{c.id}</td>
                <td className="p-3">{c.label}</td>
                <td className="p-3">{c.description || '—'}</td>
                <td className="p-3">{c.default || '—'}</td>
                <td className="p-3">
                  {c.locked ? (
                    <span className="inline-flex items-center gap-2 rounded bg-[var(--error)] px-2.5 py-0.5 text-sm">
                      <span className="material-symbols-outlocked">error</span>
                      Oui
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-2 rounded bg-[var(--success)] px-2.5 py-0.5 text-sm">
                      <span className="material-symbols-outlined">check_circle</span>
                      Non
                    </span>
                  )}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}