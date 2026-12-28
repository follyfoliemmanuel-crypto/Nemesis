import { useState } from 'react'
import { Badge, Button, Card, CardTitle, Field, SwitchRow } from '../../components/ui'
import { useAdmin } from '../context'
import { Loading, Screen, SecretField, useAction, useAdminData } from '../parts'
import type { SecretItem, ServicesStatusResponse } from '../types'

const load = async (run: ReturnType<typeof useAdmin>['run']) => {
  const status = await run<ServicesStatusResponse>('services_status')
  const { secrets } = await run<{ secrets: SecretItem[] }>('list_secrets')
  return { status, secrets }
}

function Hub({ status, onChange }: { status: ServicesStatusResponse; onChange: () => Promise<void> }) {
  const { busy, act } = useAction()
  const { services, secrets } = status
  const [url, setUrl] = useState(services.hub_url)
  const [agent, setAgent] = useState(services.agent_id)
  const [consent, setConsent] = useState(services.cloud_consent)

  const secret = (name: string, label: string, saved: boolean) => (
    <div>
      <div className="label">{label}</div>
      <SecretField
        saved={saved}
        busy={busy === name}
        placeholder={label}
        onSave={async (value) => {
          const ok = await act(name, 'Enregistré.', 'set_secret', name, value)
          if (ok) await onChange()
          return ok !== null
        }}
        onDelete={async () => {
          if (await act(name, 'Retiré.', 'delete_secret', name)) await onChange()
        }}
      />
    </div>
  )

  return (
    <Card>
      <CardTitle
        title="Serveur Cloudflare (hub)"
        subtitle="Facultatif. Relie ce PC à ton propre serveur : il reçoit l’état et l’historique du PC, et peut lui envoyer des tâches. Pour chaque PC, crée ses clés sur le hub (Réglages → Mes PC), puis recopie-les ici."
        action={<Badge tone={services.cloud_enabled ? 'success' : 'neutral'}>{services.cloud_enabled ? 'Activé' : 'Désactivé'}</Badge>}
      />
      <form
        className="space-y-4"
        onSubmit={async (event) => {
          event.preventDefault()
          if (await act('hub', 'Connexion enregistrée.', 'update_services', { hub_url: url.trim(), agent_id: agent.trim() })) await onChange()
        }}
      >
        <div className="grid gap-4 md:grid-cols-2">
          <Field label="Adresse du hub"><input className="input" value={url} onChange={(event) => setUrl(event.target.value)} placeholder="https://" /></Field>
          <Field label="Identifiant de ce PC sur le hub"><input className="input" value={agent} onChange={(event) => setAgent(event.target.value)} /></Field>
        </div>
        <Button type="submit" loading={busy === 'hub'}>Enregistrer</Button>
      </form>
      <div className="space-y-4 mt-5">
        {secret('cloud.token', 'Jeton du hub', secrets.cloud_token_saved)}
        {secret('cloud.hmac_secret', 'Secret de signature', secrets.cloud_hmac_saved)}
      </div>
      <div className="mt-4">
        <SwitchRow title="J’accepte cette liaison avec ce hub"
          description="Les tâches reçues respectent toujours les autorisations du client."
          checked={consent} onChange={setConsent} disabled={services.cloud_enabled} />
        <SwitchRow
          title="Activer la connexion au hub"
          description="Le client doit aussi autoriser « Accès réseau » dans ses Autorisations."
          checked={services.cloud_enabled}
          disabled={busy !== null}
          onChange={async (enabled) => {
            if (await act('toggle', enabled ? 'Hub activé.' : 'Hub désactivé.', 'update_services', { cloud_enabled: enabled, consent })) await onChange()
          }}
        />
      </div>
    </Card>
  )
}

export function ConnectionsScreen() {
  const { data, error, reload } = useAdminData(load)
  return (
    <Screen title="Connexions" subtitle="Les services extérieurs que NEMESIS peut joindre. Tout est éteint par défaut.">
      {!data ? (
        <Loading error={error} onRetry={() => void reload()} />
      ) : (
        <>
          <Hub key={data.status.services.agent_id} status={data.status} onChange={reload} />
          <Card>
            <CardTitle title="Secrets enregistrés" subtitle="Chiffrés sur ce PC. Leur valeur ne peut plus être affichée." />
            {data.secrets.length === 0 ? (
              <p style={{ color: 'var(--text-secondary)' }}>Aucun secret enregistré.</p>
            ) : (
              <table className="table">
                <thead><tr><th>Nom</th><th>Usage</th></tr></thead>
                <tbody>
                  {data.secrets.map((item) => (
                    <tr key={item.name}><td className="font-mono-code">{item.name}</td><td>{{ ai: 'IA', identity: 'Connexion admin', services: 'Connexions' }[item.category] || 'Autre'}</td></tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>
        </>
      )}
    </Screen>
  )
}
