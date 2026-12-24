import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { useLocation, useNavigate } from 'react-router-dom'
import { errMessage } from './context'

export function GlobalSettingsScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  const { notify } = useAdmin()
  const navigate = useNavigate()

  const [settings, setSettings] = useState<Record<string, any>>({})
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    async function load() {
      try {
        const result = await run('list_settings')
        if (result.ok) setSettings(result.settings || {})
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

  if (loading) return <div className="p-4 text-center">Chargement des paramètres globaux...</div>

  return (
    <div className="bg-[var(--bg-elevated)] rounded-lg p-6">
      <h2 className="text-xl font-bold mb-4">Paramètres globaux</h2>
      <div className="overflow-x-auto">
        <table className="min-w-full">
          <thead>
            <tr className="border-b border-[var(--border-subtle)]">
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">Nom</th>
              <th className="p-3 text-left text-xs font-medium text-[var(--text-muted)]">Valeur</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(settings).map(([key, value]) => (
              <tr key={key} className="border-b border-[var(--border-subtle)] hover:bg-[var(--bg-surface)]">
                <td className="p-3">{key}</td>
                <td className="p-3">{value !== undefined ? String(value) : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}