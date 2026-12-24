import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { Badge, Button, Card, StatCard, Spinner } from './ui'
import { useLocation, useNavigate } from 'react-router-dom'
import { errMessage } from './context'

export function AIScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  [aiStatus, setAiStatus] = useState<any>(null)
  [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  useEffect(() => {
    async function load() {
      try {
        const result = await run('ai_status')
        setAiStatus(result.ok ? result.ai : null)
      } catch (e: any) {
        notify('error', errMessage(e))
      } finally {
        setLoading(false)
      }
    }
    load()
    const id = setInterval(load, 15000)
    return () => clearInterval(id)
  }, [run])

  if (loading) return <Spinner label="Chargement de l'état IA" />

  if (!aiStatus) return <Alert tone="error" title="Impossible de charger l'état IA" />

  const hasKey = aiStatus.active.needs_key ? String(aiStatus.active.has_key || '') : ''
  const keyLabel = aiStatus.active.needs_key ? 'Clé API présente' : 'Pas de clé requise'

  return (
    <div className="p-6 bg-[var(--bg-elevated)] rounded-lg">
      <h2 className="text-xl font-bold">Intelligence artificielle</h2>

      <section>
        <Badge tone={aiStatus.active.external ? 'warning' : 'success'}>
          {aiStatus.active.provider_label}
        </Badge>
        <p>Prêt : {String(aiStatus.active.ready)}</p>
        {aiStatus.active.reason && <p>{aiStatus.active.reason}</p>}
      </section>

      <section>
        <h3>Fournisseurs</h3>
        {aiStatus.providers.map((p: any) => (
          <div key={p.id} style={{ marginBottom: '10px', padding: '8px', border: '1px solid var(--border-subtle)', borderRadius: '4px' }}>
            <strong>{p.label}</strong> {p.external ? '(distant)' : '(locale)'}
            <br/>Modèle : {p.model || '—'}
            <br/>Activé : {String(p.enabled)}
            {p.needs_key && <span>{keyLabel}</span>}
          </div>
        ))}
      </section>

      <section>
        <h3>Quotas</h3>
        <p>Global quotidien : {aiStatus.quotas?.global_daily || '—'}</p>
        <p>Par profil quotidien : {aiStatus.quotas?.per_profile_daily || '—'}</p>
      </section>

      <section>
        <h3>Déclaration</h3>
        <p>{aiStatus.disclosure}</p>
      </section>
    </div>
  )
}