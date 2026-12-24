import { useEffect, useState } from 'react'
import { useApp } from '../lib/app-context'
import { Badge, Button, Card, Spinner } from '../components/ui'
import { useLocation, useNavigate } from 'react-router-dom'

export function ActivityPage() {
  const { boot, refresh } = useApp()
  const [activities, setActivities] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  useEffect(() => {
    async function load() {
      try {
        // Utilisez la méthode list_activity depuis le pont
        const result = await boot.services_status // placeholder - utilisez list_activity du pont
        setActivities(result?.dashboard?.total_events !== undefined ? [] : [])
        // Note: utilisation du dashboard.events existant
        setActivities(boot.dashboard.events?.slice(0, 20) || [])
      } catch (e: any) {
        notify('error', errMessage(e))
      } finally {
        setLoading(false)
      }
    }
    load()
    const id = setInterval(load, 30000)
    return () => clearInterval(id)
  }, [])

  if (loading) return <Spinner label="Chargement de l'historique" />

  return (
    <div className="p-6 bg-[var(--bg-elevated)] rounded-lg">
      <h2 className="text-xl font-bold mb-6">Historique d'activité</h2>

      {activities.length === 0 ? (
        <p className="text-[12px] text-[var(--text-secondary)]">
          Aucune activité enregistrée. Le suivi d'activité commence dès que vous utilisez NEMESIS.
        </p>
      ) : (
        <div className="space-y-3 max-h-96 overflow-y-auto">
          {activities.map((activity: any, index: number) => (
            <div
              key={index}
              className="flex items-start gap-3 p-3 rounded-xl bg-[var(--bg-surface)] border border-[var(--border-subtle)]"
            >
              <span className="flex-shrink-0 mt-1">
                {index + 1}
              </span>
              <div className="flex-1 min-w-0">
                <p className="text-[12px] font-medium" style={{ color: 'var(--text-primary)' }}>
                  {activity.action || 'Action inconnue'}
                </p>
                <p className="text-[11px] text-[var(--text-secondary)]">
                  {activity.target || 'Cible inconnue'}
                </p>
                <p className="text-[10px] text-[var(--text-secondary)]">
                  {activity.timestamp ? new Date(activity.timestamp).toLocaleString() : '—'}
                </p>
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="mt-6 flex gap-2">
        <Button variant="secondary" onClick={() => void refresh()}>Actualiser</Button>
        <Button variant="ghost" onClick={() => void navigate('dashboard')}>Retour au tableau de bord</Button>
      </div>
    </div>
  )
}