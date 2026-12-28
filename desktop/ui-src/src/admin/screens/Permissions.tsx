import { useCallback, useState } from 'react'
import { Badge, Card, CardTitle } from '../../components/ui'
import type { Tone } from '../../components/ui'
import { useAdmin } from '../context'
import { Loading, Screen, useAction, useAdminData } from '../parts'
import type { LocalProfile, PermissionMode, ProfilePermission } from '../types'

const MODES: Record<PermissionMode, { label: string; tone: Tone }> = {
  allowed: { label: 'Autorisé', tone: 'success' },
  confirm: { label: 'Demander', tone: 'warning' },
  denied: { label: 'Refusé', tone: 'danger' },
}
const ORDER: PermissionMode[] = ['allowed', 'confirm', 'denied']

export function PermissionsScreen() {
  const [profile, setProfile] = useState('local')
  const load = useCallback(
    async (run: ReturnType<typeof useAdmin>['run']) => {
      const { profiles } = await run<{ profiles: LocalProfile[] }>('list_profiles')
      const current = profiles.some((item) => item.id === profile) ? profile : profiles[0]?.id
      if (!current) return { profiles, current: '', permissions: [], folders: [] }
      const result = await run<{ permissions: ProfilePermission[]; watched_folders: string[] }>('list_profile_permissions', current)
      return { profiles, current, permissions: result.permissions, folders: result.watched_folders }
    },
    [profile]
  )
  const { data, error, reload } = useAdminData(load)
  const { busy, act } = useAction()

  return (
    <Screen
      title="Autorisations"
      subtitle="L’utilisateur choisit. Toi, tu fixes la limite à ne pas dépasser : le plus strict des deux s’applique."
      action={
        data && data.profiles.length > 1 ? (
          <select className="select" style={{ width: 'auto' }} aria-label="Profil" value={data.current} onChange={(event) => setProfile(event.target.value)}>
            {data.profiles.map((item) => <option key={item.id} value={item.id}>{item.display_name}</option>)}
          </select>
        ) : undefined
      }
    >
      {!data ? (
        <Loading error={error} onRetry={() => void reload()} />
      ) : (
        <>
          {data.permissions.length === 0 && <Card>Aucun profil sur ce PC. Ouvre d’abord NEMESIS une fois : ses autorisations apparaîtront ici.</Card>}
          <Card>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr><th>Action</th><th>Choix de l’utilisateur</th><th>Ta limite</th><th>Appliqué</th></tr>
                </thead>
                <tbody>
                  {data.permissions.map((item) => (
                    <tr key={item.capability}>
                      <td>
                        <div className="font-semibold">{item.label}</div>
                        <div className="text-[12px]" style={{ color: 'var(--text-secondary)' }}>{item.description}</div>
                      </td>
                      <td>{MODES[item.local_mode]?.label || item.local_mode}</td>
                      <td>
                        {item.locked ? (
                          <span style={{ color: 'var(--text-secondary)' }}>Toujours refusé</span>
                        ) : (
                          <select
                            className="select"
                            aria-label={`Limite pour ${item.label}`}
                            value={item.ceiling ?? ''}
                            disabled={busy !== null}
                            onChange={async (event) => {
                              const mode = event.target.value
                              const ok = mode
                                ? await act('limit', 'Limite enregistrée.', 'set_permission_ceiling', item.capability, mode, [])
                                : await act('limit', 'Limite retirée.', 'clear_permission_ceiling', item.capability)
                              if (ok) await reload()
                            }}
                          >
                            <option value="">Aucune limite</option>
                            {ORDER.filter((mode) => mode !== 'allowed' && !(item.on_off && mode === 'confirm')).map((mode) => (
                              <option key={mode} value={mode}>{mode === 'confirm' ? 'Toujours demander' : 'Refuser'}</option>
                            ))}
                            {item.ceiling === 'allowed' && <option value="allowed">Autorisé</option>}
                          </select>
                        )}
                      </td>
                      <td><Badge tone={MODES[item.effective_mode].tone}>{MODES[item.effective_mode].label}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
          <Card>
            <CardTitle title="Dossiers autorisés par l’utilisateur" subtitle="NEMESIS ne lit et ne range que dans ces dossiers. L’utilisateur les choisit lui-même." />
            {data.folders.length === 0 ? (
              <p style={{ color: 'var(--text-secondary)' }}>Aucun dossier pour l’instant.</p>
            ) : (
              <ul className="font-mono-code text-[12px] space-y-1.5">{data.folders.map((folder) => <li key={folder} className="break-all">{folder}</li>)}</ul>
            )}
          </Card>
        </>
      )}
    </Screen>
  )
}
