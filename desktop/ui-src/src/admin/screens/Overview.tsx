import { ArrowRight } from 'lucide-react'
import { Badge, Button, Card, CardTitle } from '../../components/ui'
import { formatBytes } from '../../lib/format'
import { useAdmin } from '../context'
import { Loading, Screen, useAdminData } from '../parts'
import type { MetricsOverview } from '../types'

const load = (run: ReturnType<typeof useAdmin>['run']) => run<MetricsOverview>('metrics_overview')

export function OverviewScreen() {
  const { navigate, user } = useAdmin()
  const { data, error, reload } = useAdminData(load)
  const next = [
    { id: 'ai', title: 'Brancher une IA', text: 'Clé API d’un fournisseur, ou modèle local avec Ollama.' },
    { id: 'permissions', title: 'Fixer des limites', text: 'Ce que NEMESIS ne pourra jamais dépasser sur ce PC.' },
    { id: 'updates', title: 'Mises à jour', text: 'Choisir le dépôt GitHub et vérifier les versions.' },
  ]
  return (
    <Screen title="Vue d’ensemble" subtitle="L’état de l’installation sur ce PC.">
      {!data ? (
        <Loading error={error} onRetry={() => void reload()} />
      ) : (
        <Card>
          <CardTitle title="Installation" />
          <table className="table">
            <tbody>
              <tr><td>Version</td><td>{data.app.version}</td></tr>
              <tr><td>Profils sur ce PC</td><td>{data.runtime.profiles}</td></tr>
              <tr><td>Demandes à l’IA aujourd’hui</td><td>{data.ai.today.total}{data.ai.today.errors > 0 && <> <Badge tone="danger">{data.ai.today.errors} en erreur</Badge></>}</td></tr>
              <tr><td>Base administrateur</td><td>{formatBytes(data.runtime.core_db_size_bytes)}</td></tr>
              <tr>
                <td>Codes de récupération restants</td>
                <td>{user.recovery_codes_remaining} {user.recovery_codes_remaining < 3 && <Badge tone="warning">Bientôt épuisés</Badge>}</td>
              </tr>
            </tbody>
          </table>
        </Card>
      )}
      <Card>
        <CardTitle title="Réglages principaux" />
        {next.map((item) => (
          <div key={item.id} className="flex items-center justify-between gap-4 py-2.5">
            <div>
              <div className="font-semibold">{item.title}</div>
              <div style={{ color: 'var(--text-secondary)' }}>{item.text}</div>
            </div>
            <Button size="sm" icon={ArrowRight} onClick={() => navigate(item.id)}>Ouvrir</Button>
          </div>
        ))}
      </Card>
    </Screen>
  )
}
