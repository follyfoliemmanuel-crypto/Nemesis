import { Badge, Button, Card, CardTitle } from '../../components/ui'
import { formatBytes } from '../../lib/format'
import { useAdmin } from '../context'
import { Loading, Screen, useAction, useAdminData } from '../parts'
import type { DatabaseStatus } from '../types'

const load = (run: ReturnType<typeof useAdmin>['run']) => run<DatabaseStatus>('database_status')

export function DatabaseScreen() {
  const { data, error, reload } = useAdminData(load)
  const { busy, act } = useAction()
  const rows = data ? [{ name: 'Administration', ...data.core }, ...data.profiles.map((item) => ({ name: `Profil ${item.profile_id}`, ...item }))] : []
  const tools = [
    {
      key: 'backup', title: 'Sauvegarder', text: 'Copie toutes les bases dans le dossier « backups » de NEMESIS.', button: 'Sauvegarder',
      go: () => act<{ stored: number }>('backup', (r) => `${r.stored} base(s) sauvegardée(s).`, 'database_backup'),
    },
    {
      key: 'export', title: 'Exporter', text: 'Écrit un résumé lisible, sans clé ni mot de passe, dans « exports ».', button: 'Exporter',
      go: () => act<{ name: string }>('export', (r) => `Export créé : ${r.name}`, 'database_export'),
    },
    {
      key: 'vacuum', title: 'Compacter', text: 'Récupère la place inutilisée. Aucune donnée n’est perdue.', button: 'Compacter',
      go: async () => {
        await act('vacuum', 'Bases compactées.', 'database_vacuum')
        await reload()
      },
    },
  ]
  return (
    <Screen title="Base de données" subtitle="Tout est stocké sur ce PC.">
      {!data ? (
        <Loading error={error} onRetry={() => void reload()} />
      ) : (
        <>
          <Card>
            <table className="table">
              <thead><tr><th>Base</th><th>Taille</th><th>État</th></tr></thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.name}>
                    <td>{row.name}</td>
                    <td>{row.exists ? formatBytes(row.size_bytes) : '—'}</td>
                    <td><Badge tone={!row.exists ? 'neutral' : row.integrity.ok ? 'success' : 'danger'}>{!row.exists ? 'Pas encore créée' : row.integrity.ok ? 'En bon état' : 'Endommagée'}</Badge></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
          <Card>
            <CardTitle title="Outils" />
            {tools.map((tool) => (
              <div key={tool.key} className="flex items-center justify-between gap-4 py-2.5">
                <div>
                  <div className="font-semibold">{tool.title}</div>
                  <div style={{ color: 'var(--text-secondary)' }}>{tool.text}</div>
                </div>
                <Button loading={busy === tool.key} disabled={busy !== null} onClick={() => void tool.go()}>{tool.button}</Button>
              </div>
            ))}
          </Card>
        </>
      )}
    </Screen>
  )
}
