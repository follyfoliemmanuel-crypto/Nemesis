import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { Badge, Button, Card, StatCard, Spinner } from './ui'
import { Alert as AlertOriginal } from './ui'
import { useLocation, useNavigate } from 'react-router-dom'
import { errMessage } from './context'

export function DashboardScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  const [runtime, setRuntime] = useState<any>(null)
  const [metrics, setMetrics] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const navigate = useNavigate()
  const location = useLocation()

  useEffect(() => {
    async function load() {
      try {
        const [runtimeResult, metricsResult] = await Promise.all([
          run('runtime_info'),
          run('metrics_overview'),
        ])
        setRuntime(runtimeResult.ok ? runtimeResult : null)
        setMetrics(metricsResult.ok ? metricsResult : null)
      } catch (e: any) {
        // alert(errMessage(e))  // Debug
      } finally {
        setLoading(false)
      }
    }
    load()
    const id = setInterval(load, 30000)
    return () => clearInterval(id)
  }, [run])

  if (loading) return <Spinner label="Chargement du tableau de bord" />

  if (!runtime) return <p className="text-red-600">Impossible de charger le tableau de bord</p>

  return (
    <div className="p-6 bg-[var(--bg-elevated)] rounded-lg">
      <h2 className="text-xl font-bold mb-6">Tableau de bord</h2>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
        <Card>
          <div className="p-4">{runtime.app}</div>
        </Card>
        <Card>
          <div className="p-4">{runtime.version}</div>
        </Card>
        <Card>
          <div className="p-4">{String(runtime.owner_configured)}</div>
        </Card>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <Card>
          <div className="p-4">Sessions admin actives: {String(runtime?.runtime?.active_admin_sessions || '0')}</div>
        </Card>
        <Card>
          <div className="p-4">Profils: {String(runtime?.runtime?.profiles || '0')}</div>
        </Card>
        <Card>
          <div className="p-4">Base de données core: {String(runtime?.runtime?.core_db_exists ? 'existe' : 'absente')}</div>
        </Card>
      </div>

      {metrics && (
        <div className="mt-6">
          <h3 className="text-semibold mb-3">Métriques IA</h3>
          <p>Erreurs aujourd'hui: {metrics.ai?.today?.errors || 0}</p>
          <p>Erreurs totales (7 derniers jours): {Object.keys(metrics.ai?.days || {}).length}</p>
          <p>Providers: {Object.keys(metrics.ai?.providers || {}).length}</p>
        </div>
      )}
    </div>
  )
}