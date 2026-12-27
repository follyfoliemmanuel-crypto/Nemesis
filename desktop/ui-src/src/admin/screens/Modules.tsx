import { Badge, Card } from '../../components/ui'
import type { Tone } from '../../components/ui'
import { useAdmin } from '../context'
import { Loading, Screen, useAdminData } from '../parts'
import type { ModuleInfo } from '../types'

const load = async (run: ReturnType<typeof useAdmin>['run']) => (await run<{ modules: ModuleInfo[] }>('list_modules')).modules

const STATES: Record<string, { label: string; tone: Tone }> = {
  partiel: { label: 'En partie disponible', tone: 'warning' },
  socle: { label: 'Base posée', tone: 'info' },
  non_commence: { label: 'Pas commencé', tone: 'neutral' },
}

export function ModulesScreen() {
  const { data, error, reload } = useAdminData(load)
  return (
    <Screen title="Modules" subtitle="Où en est chaque partie de NEMESIS. Page d’information : aucun module ne peut être activé ou coupé pour l’instant.">
      {!data ? (
        <Loading error={error} onRetry={() => void reload()} />
      ) : (
        <Card>
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Module</th><th>État</th></tr></thead>
              <tbody>
                {data.map((item) => {
                  const state = STATES[item.status || ''] || { label: item.status || '—', tone: 'neutral' as Tone }
                  return (
                    <tr key={item.id}>
                      <td>
                        <div className="font-semibold">{item.name}</div>
                        <div className="text-[12px]" style={{ color: 'var(--text-secondary)' }}>{item.description}</div>
                      </td>
                      <td><Badge tone={state.tone}>{state.label}</Badge></td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </Screen>
  )
}
