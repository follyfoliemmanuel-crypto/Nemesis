import { useState } from 'react'
import { Alert, Badge, Button, Card, CardTitle, Field, SwitchRow } from '../../components/ui'
import { useAdmin } from '../context'
import { Loading, Screen, SecretField, useAction, useAdminData } from '../parts'
import type { AIAdminStatus, ProviderAdminInfo } from '../types'

type Status = { ai: AIAdminStatus }
const load = async (run: ReturnType<typeof useAdmin>['run']) => (await run<Status>('ai_status')).ai

const REASONS: Record<string, string> = {
  no_provider: 'Aucune IA choisie. Le rangement et les automatisations fonctionnent sans elle.',
  disabled: 'Le fournisseur choisi est désactivé.',
  missing_key: 'Il manque la clé API du fournisseur choisi.',
  missing_model: 'Il manque le modèle du fournisseur choisi.',
}

function Provider({ info, onChange }: { info: ProviderAdminInfo; onChange: () => Promise<void> }) {
  const { busy, act } = useAction()
  const [model, setModel] = useState(info.model)
  const [url, setUrl] = useState(info.base_url)
  const [timeout, setTimeoutValue] = useState(String(info.timeout_seconds))
  const [probe, setProbe] = useState<{ ok: boolean; message: string; models?: string[] } | null>(null)
  const urlKey = info.id === 'ollama' ? 'ollama_url' : 'base_url'
  const dirty = model !== info.model || url !== info.base_url || timeout !== String(info.timeout_seconds)
  const suggestions = [...new Set([...(probe?.models || []), ...info.models, info.default_model].filter(Boolean))]

  const update = async (key: string, data: Record<string, unknown>, message: string) => {
    if (await act(key, message, 'ai_update_provider', info.id, data)) await onChange()
  }

  return (
    <Card>
      <CardTitle
        title={info.label}
        subtitle={info.description}
        action={<Badge tone={info.external ? 'warning' : 'success'}>{info.external ? 'Passe par Internet' : 'Reste sur ce PC'}</Badge>}
      />
      <SwitchRow
        title="Activé"
        checked={info.enabled}
        disabled={busy !== null}
        onChange={(enabled) => void update('enabled', { enabled }, enabled ? `${info.label} activé.` : `${info.label} désactivé.`)}
      />
      <div className="space-y-4 mt-2">
        {info.needs_key && (
          <div>
            <div className="label">Clé API</div>
            <SecretField
              saved={info.has_key}
              busy={busy === 'key'}
              placeholder="Colle la clé API"
              onSave={async (value) => {
                const ok = await act('key', 'Clé enregistrée.', 'ai_set_key', info.id, value)
                if (ok) await onChange()
                return ok !== null
              }}
              onDelete={async () => {
                if (await act('key', 'Clé retirée.', 'ai_delete_key', info.id)) await onChange()
              }}
            />
          </div>
        )}
        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault()
            void update('save', { model: model.trim(), [urlKey]: url.trim(), timeout_seconds: Number(timeout) }, 'Réglages enregistrés.')
          }}
        >
          <div className="grid gap-4 md:grid-cols-2">
            <Field label="Modèle">
              <input className="input" list={`models-${info.id}`} value={model} onChange={(event) => setModel(event.target.value)} placeholder={info.default_model} />
              <datalist id={`models-${info.id}`}>{suggestions.map((item) => <option key={item} value={item} />)}</datalist>
            </Field>
            <Field label="Délai maximum (secondes)">
              <input className="input" type="number" min={5} max={300} value={timeout} onChange={(event) => setTimeoutValue(event.target.value)} />
            </Field>
          </div>
          <Field label="Adresse du service" hint={info.has_key ? 'Ta clé enregistrée sera envoyée à cette adresse. N’indique qu’un service de confiance.' : undefined}>
            <input className="input" value={url} onChange={(event) => setUrl(event.target.value)} />
          </Field>
          <div className="flex flex-wrap items-center gap-2">
            <Button type="submit" variant="primary" disabled={!dirty} loading={busy === 'save'}>Enregistrer</Button>
            <Button
              type="button"
              loading={busy === 'probe'}
              onClick={async () => setProbe(await act<{ ok: boolean; message: string; models?: string[] }>('probe', '', 'ai_probe', info.id))}
            >
              Tester la connexion
            </Button>
          </div>
        </form>
        {probe && <Alert tone={probe.ok ? 'success' : 'warning'}>{probe.message}</Alert>}
      </div>
    </Card>
  )
}

function Quotas({ quotas, onChange }: { quotas: AIAdminStatus['quotas']; onChange: () => Promise<void> }) {
  const { busy, act } = useAction()
  const [total, setTotal] = useState(String(quotas.global_daily))
  const [each, setEach] = useState(String(quotas.per_profile_daily))
  return (
    <Card>
      <CardTitle title="Limites par jour" subtitle="Pour éviter une facture surprise chez un fournisseur payant." />
      <form
        className="grid gap-4 md:grid-cols-[1fr_1fr_auto] items-end"
        onSubmit={async (event) => {
          event.preventDefault()
          if (await act('quotas', 'Limites enregistrées.', 'ai_set_quotas', { global_daily: Number(total), per_profile_daily: Number(each) })) await onChange()
        }}
      >
        <Field label="Demandes pour tout le PC">
          <input className="input" type="number" min={0} value={total} onChange={(event) => setTotal(event.target.value)} />
        </Field>
        <Field label="Demandes par profil">
          <input className="input" type="number" min={0} value={each} onChange={(event) => setEach(event.target.value)} />
        </Field>
        <Button type="submit" loading={busy !== null}>Enregistrer</Button>
      </form>
    </Card>
  )
}

export function AIScreen() {
  const { data, error, reload } = useAdminData(load)
  const { busy, act } = useAction()
  const [open, setOpen] = useState<string | null>(null)
  if (!data) {
    return <Screen title="IA et clés API" subtitle="Le client utilise l’IA choisie ici, sans jamais voir la clé."><Loading error={error} onRetry={() => void reload()} /></Screen>
  }
  const shown = data.providers.find((item) => item.id === (open ?? (data.default_provider === 'none' ? data.providers[0]?.id : data.default_provider)))
  return (
    <Screen title="IA et clés API" subtitle="Le client utilise l’IA choisie ici, sans jamais voir la clé.">
      <Card>
        <CardTitle
          title="IA utilisée par NEMESIS"
          action={<Badge tone={data.active.ready ? 'success' : 'neutral'}>{data.active.ready ? 'Prête' : 'Inactive'}</Badge>}
        />
        <select
          className="select"
          aria-label="IA utilisée"
          value={data.default_provider}
          disabled={busy !== null}
          onChange={async (event) => {
            const id = event.target.value
            if (await act('default', 'IA choisie.', 'ai_set_default_provider', id)) {
              setOpen(id === 'none' ? null : id)
              await reload()
            }
          }}
        >
          <option value="none">Aucune</option>
          {data.providers.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
        </select>
        {!data.active.ready && data.active.reason && (
          <p className="hint mt-2">{REASONS[data.active.reason] || data.active.reason}</p>
        )}
      </Card>
      <div className="flex flex-wrap gap-1" role="group" aria-label="Fournisseur à configurer">
        {data.providers.map((item) => (
          <button key={item.id} type="button" className={`tab ${item.id === shown?.id ? 'tab-active' : ''}`} aria-pressed={item.id === shown?.id} onClick={() => setOpen(item.id)}>
            {item.label}
          </button>
        ))}
      </div>
      {shown && <Provider key={shown.id} info={shown} onChange={reload} />}
      <Quotas quotas={data.quotas} onChange={reload} />
    </Screen>
  )
}
