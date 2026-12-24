import { useEffect, useState } from 'react'
import { useApp, errMessage } from '../lib/app-context'
import { useLocation, useNavigate } from 'react-router-dom'

export function ActivityPage() {
  const { boot, notify, navigate } = useApp()
  const [activities, setActivities] = useState<any[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    async function load() {
      try {
        const recentActivity = boot.dashboard.recent_activity
        if (recentActivity) setActivities(recentActivity.slice(0, 20))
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

  if (loading) return <div className="p-4 text-center">Chargement de l'historique...</div>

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
        <button className="btn btn-secondary" onClick={() => void navigate('dashboard')}>Actualiser</button>
        <button className="btn ghost" onClick={() => void navigate('dashboard')}>Retour au tableau de bord</button>
      </div>
    </div>
  )
}