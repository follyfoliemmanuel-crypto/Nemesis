import { useState } from 'react'
import { Download, RefreshCw } from 'lucide-react'
import { Alert, Button, Card, CardTitle, Field, SwitchRow } from '../../components/ui'
import { useAdmin } from '../context'
import { Loading, Screen, useAction, useAdminData } from '../parts'
import type { UpdatesStatus } from '../types'

const load = (run: ReturnType<typeof useAdmin>['run']) => run<UpdatesStatus>('updates_status')

function Source({ status, onChange }: { status: UpdatesStatus; onChange: () => Promise<void> }) {
  const { busy, act } = useAction()
  const [repo, setRepo] = useState(status.update_repo)
  return (
    <Card>
      <CardTitle title="Source" subtitle="Les versions sont lues dans les « Releases » de ce dépôt GitHub." />
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={async (event) => {
          event.preventDefault()
          if (await act('repo', 'Dépôt enregistré.', 'update_services', { update_repo: repo.trim() })) await onChange()
        }}
      >
        <Field label="Dépôt GitHub" className="flex-1 min-w-[220px]">
          <input className="input" value={repo} onChange={(event) => setRepo(event.target.value)} placeholder="proprietaire/depot" />
        </Field>
        <Button type="submit" loading={busy === 'repo'} disabled={repo.trim() === status.update_repo}>Enregistrer</Button>
      </form>
      <SwitchRow
        title="Autoriser la vérification"
        description="NEMESIS contacte GitHub. Rien n’est installé tout seul."
        checked={status.check_updates}
        disabled={busy !== null}
        onChange={async (value) => {
          if (await act('toggle', value ? 'Vérification autorisée.' : 'Vérification désactivée.', 'update_services', { check_updates: value })) await onChange()
        }}
      />
    </Card>
  )
}

export function UpdatesScreen() {
  const { data, error, reload } = useAdminData(load)
  const { busy, act } = useAction()
  const [file, setFile] = useState<{ path: string } | null>(null)
  if (!data) {
    return <Screen title="Mises à jour" subtitle="Vérifier et télécharger une nouvelle version."><Loading error={error} onRetry={() => void reload()} /></Screen>
  }
  const latest = data.latest
  return (
    <Screen title="Mises à jour" subtitle="Vérifier et télécharger une nouvelle version.">
      <Card>
        <CardTitle
          title={`Version installée : ${data.current_version}`}
          subtitle={!latest ? 'Pas encore vérifié depuis l’ouverture.' : latest.update_available ? `La version ${latest.latest_version} est disponible.` : 'Tu as la dernière version.'}
          action={
            <Button
              icon={RefreshCw}
              loading={busy === 'check'}
              disabled={!data.check_updates || !data.update_repo}
              onClick={async () => {
                if (await act('check', 'Vérification terminée.', 'check_updates')) await reload()
              }}
            >
              Vérifier
            </Button>
          }
        />
        {latest?.update_available && (
          <Button
            variant="primary"
            icon={Download}
            loading={busy === 'download'}
            onClick={async () => setFile(await act<{ path: string }>('download', 'Installateur téléchargé et vérifié.', 'download_update', ''))}
          >
            Télécharger l’installateur
          </Button>
        )}
        {file && <div className="mt-3"><Alert tone="success" title="Prêt à installer">Ferme NEMESIS, puis lance : <span className="font-mono-code break-all">{file.path}</span></Alert></div>}
      </Card>
      <Source status={data} onChange={reload} />
    </Screen>
  )
}
