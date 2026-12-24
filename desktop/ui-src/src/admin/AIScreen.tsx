import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { useLocation, useNavigate } from 'react-router-dom'
import { errMessage } from './context'

export function AIScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  const { notify, runtime } = useAdmin()
  const navigate = useNavigate()

  const [aiStatus, setAiStatus] = useState<any>(null)
  const [loading, setLoading] = useState(true)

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

  if (loading) return <div className="p-4 text-center">Chargement de l'état IA...</div>

  if (!aiStatus) return <div className="p-4 text-center" style={{ color: 'var(--error)' }}>Impossible de charger l'état IA</div>

  const hasKey = aiStatus.active.needs_key ? String(aiStatus.active.has_key || '') : ''
  const keyLabel = aiStatus.active.needs_key ? 'Clé API présente' : 'Pas de clé requise'

  return (
    <div className="p-6 bg-[var(--bg-elevated)] rounded-lg">
      <h2 className="text-xl font-bold">Intelligence artificielle</h2>

      <section className="mb-4">
        <span className="inline-flex items-center gap-2 rounded bg-[var(--accent-soft)] px-2.5 py-0.5 text-sm">
          {aiStatus.active.external ? <span className="text-[var(--warning)]">Fournisseur distant</span> : <span className="text-[var(--success)]">Modèle local</span>}
        </span>
        <p>Prêt : {String(aiStatus.active.ready)}</p>
        {aiStatus.active.reason && <p>{aiStatus.active.reason}</p>}
      </section>

      <section className="mb-4">
        <h3 className="text-sm font-medium mb-2">Fournisseurs</h3>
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
        <h3 className="text-sm font-medium mb-2">Quotas</h3>
        <p>Global quotidien : {aiStatus.quotas?.global_daily || '—'}</p>
        <p>Par profil quotidien : {aiStatus.quotas?.per_profile_daily || '—'}</p>
      </section>

      <section>
        <h3 className="text-sm font-medium mb-2">Déclaration</h3>
        <p>{aiStatus.disclosure}</p>
      </section>
    </div>
  )
}