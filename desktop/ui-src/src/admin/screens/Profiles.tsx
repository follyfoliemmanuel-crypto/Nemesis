import { useState } from 'react'
import { Badge, Button, Card, CardTitle, Field } from '../../components/ui'
import { formatBytes } from '../../lib/format'
import { useAdmin } from '../context'
import { ConfirmModal, Loading, Screen, useAction, useAdminData } from '../parts'
import type { LocalProfile } from '../types'

const load = async (run: ReturnType<typeof useAdmin>['run']) => (await run<{ profiles: LocalProfile[] }>('list_profiles')).profiles

export function ProfilesScreen() {
  const { data, error, reload } = useAdminData(load)
  const { busy, act } = useAction()
  const [id, setId] = useState('')
  const [name, setName] = useState('')
  const [editing, setEditing] = useState<{ id: string; name: string } | null>(null)
  const [deleting, setDeleting] = useState<LocalProfile | null>(null)
  return (
    <Screen title="Profils" subtitle="Un profil = ses dossiers, ses règles et ses autorisations. Sans mot de passe côté client.">
      {!data ? (
        <Loading error={error} onRetry={() => void reload()} />
      ) : (
        <>
          <Card>
            <div className="table-wrap">
              <table className="table">
                <thead><tr><th>Nom</th><th>Identifiant</th><th>Données</th><th /></tr></thead>
                <tbody>
                  {data.map((item) => (
                    <tr key={item.id}>
                      <td>
                        {editing?.id === item.id ? (
                          <form
                            className="flex gap-2"
                            onSubmit={async (event) => {
                              event.preventDefault()
                              if (await act('rename', 'Profil renommé.', 'rename_profile', item.id, editing.name.trim())) {
                                setEditing(null)
                                await reload()
                              }
                            }}
                          >
                            <input className="input" aria-label="Nouveau nom" value={editing.name} onChange={(event) => setEditing({ id: item.id, name: event.target.value })} autoFocus />
                            <Button type="submit" size="sm" loading={busy === 'rename'} disabled={!editing.name.trim()}>OK</Button>
                          </form>
                        ) : (
                          <>{item.display_name} {item.default && <Badge>Principal</Badge>}</>
                        )}
                      </td>
                      <td className="font-mono-code text-[12px]">{item.id}</td>
                      <td>{item.db_exists ? formatBytes(item.db_size_bytes || 0) : 'Jamais ouvert'}</td>
                      <td>
                        <div className="flex justify-end gap-2">
                          <Button size="sm" onClick={() => setEditing({ id: item.id, name: item.display_name })}>Renommer</Button>
                          {!item.default && <Button size="sm" variant="danger" onClick={() => setDeleting(item)}>Supprimer</Button>}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
          <Card>
            <CardTitle title="Nouveau profil" />
            <form
              className="grid gap-4 md:grid-cols-[1fr_1fr_auto] items-end"
              onSubmit={async (event) => {
                event.preventDefault()
                if (await act('create', 'Profil créé.', 'create_profile', id.trim(), name.trim() || null)) {
                  setId('')
                  setName('')
                  await reload()
                }
              }}
            >
              <Field label="Identifiant (minuscules, sans espace)"><input className="input" value={id} onChange={(event) => setId(event.target.value)} placeholder="famille" /></Field>
              <Field label="Nom affiché"><input className="input" value={name} onChange={(event) => setName(event.target.value)} placeholder="Famille" /></Field>
              <Button type="submit" variant="primary" loading={busy === 'create'} disabled={!id.trim()}>Créer</Button>
            </form>
          </Card>
        </>
      )}
      {deleting && (
        <ConfirmModal
          title={`Supprimer le profil « ${deleting.display_name} » ?`}
          confirm="Supprimer définitivement"
          busy={busy === 'delete'}
          onClose={() => setDeleting(null)}
          onConfirm={async () => {
            if (await act('delete', 'Profil supprimé.', 'delete_profile', deleting.id)) await reload()
            setDeleting(null)
          }}
        >
          Ses règles, son historique et ses réglages seront effacés, sans retour possible. Les fichiers rangés sur le PC ne sont pas touchés.
        </ConfirmModal>
      )}
    </Screen>
  )
}
