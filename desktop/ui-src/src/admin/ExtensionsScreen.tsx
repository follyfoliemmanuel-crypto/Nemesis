import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { useLocation, useNavigate } from 'react-router-dom'
import { errMessage } from './context'

export function ExtensionsScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  const { notify } = useAdmin()
  const navigate = useNavigate()

  const [extensions, setExtensions] = useState<any[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    async function load() {
      try {
        const result = await run('list_extensions')
        if (result.ok) setExtensions(result.extensions || [])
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

  if (loading) return <div className="p-4 text-center">Chargement des extensions...</div>

  return (
    <div className="bg-[var(--bg-elevated)] rounded-lg p-6">
      <h2 className="text-xl font-bold mb-4">Extensions</h2>
      <div className="overflow-x-auto rounded-lg border border-[var(--border-subtle)]">
        <table className="min-w-full">
          <thead>
            <tr className="border-b border-[var(--border-subtle)]">
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">Nom</th>
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">Version</th>
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">Actif</th>
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">Détails</th>
            </tr>
          </thead>
          <tbody>
            {extensions.map((ex: any) => (
              <tr key={ex.id} className="border-b border-[var(--border-subtle)] hover:bg-[var(--bg-surface)]">
                <td className="p-3">{ex.name}</td>
                <td className="p-3">{ex.version || '—'}</td>
                <td className="p-3">
                  {ex.active ? (
                    <span className="inline-flex items-center gap-2 rounded bg-[var(--success)] px-2.5 py-0.5 text-sm">
                      <span className="material-symbols-outlined">check_circle</span>
                      Actif
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-2 rounded bg-[var(--error)] px-2.5 py-0.5 text-sm">
                      <span className="material-symbols-outlined">error</span>
                      Inactif
                    </span>
                  )}
                </td>
                <td className="p-3">{ex.changelog ? 'Disponible' : 'Aucune'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}