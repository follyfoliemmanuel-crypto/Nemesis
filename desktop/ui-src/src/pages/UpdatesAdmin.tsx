import { useEffect, useState } from 'react'
import { useApp } from '../lib/app-context'
import { Badge, Button, Card, CardTitle, Spinner } from '../components/ui'
import { useLocation, useNavigate } from 'react-router-dom'

const UPDATE_API = 'https://nemesis-api.ne.mes/api/updates'

export function UpdatesAdminPage() {
  const { refresh, notify, call } = useApp()
  const [updating, setUpdating] = useState(false)
  const [published, setPublished] = useState<{
    version: string
    published: string
    changelog: string
    severity: 'critical' | 'security' | 'feature' | 'low'
    active: boolean
  } | null>(null)
  const [history, setHistory] = useState<{
    version: string
    published: string
    changelog: string
    severity: string
  }[]>([])
  const [loading, setLoading] = useState(true)
  const navigate = useNavigate()
  const location = useLocation()

  // Charger l'historique et la version publiée au montage
  useEffect(() => {
    async function load() {
      try {
        // Récupérer l'historique des publications
        const result = await call('get_global_settings')
        // Extraire les infos de mise à jour des settings globaux
        const updateHistory = result?.global_settings?.update_history || []
        setHistory(
          Array.isArray(updateHistory)
            ? updateHistory
                .sort((a: any, b: any) => new Date(b.published).getTime() - new Date(a.published).getTime())
                .slice(0, 10)
                .map((h: any) => ({
                  version: h.version || 'unknown',
                  published: h.published || new Date().toISOString(),
                  changelog: h.changelog || '',
                  severity: h.severity || 'low',
                }))
            : []
        )

        // Récupérer la version actuellement publiée
        const current = result?.global_settings?.current_version || '1.1.0'
        const lastPublished = result?.global_settings?.last_published || null

        if (lastPublished) {
          setPublished({
            version: current,
            published: lastPublished,
            changelog: '',
            severity: 'low',
          })
        }

        setLoading(false)
      } catch (error) {
        console.error('Erreur chargement mises à jour admin :', error)
        notify('error', 'Impossible de charger les informations de mise à jour.')
        setLoading(false)
      }
    }

    load()

    // Écouter les modifications globales
    const interval = setInterval(load, 30000)
    return () => clearInterval(interval)
  }, [refresh, notify, call])

  // Publier une nouvelle version
  const publishUpdate = async (e: React.FormEvent) => {
    e.preventDefault()
    setUpdating(true)

    const form = e.target as HTMLFormElement
    const formData = new FormData(form)
    const version = formData.get('version') as string
    const changelog = formData.get('changelog') as string
    const severity = formData.get('severity') as 'critical' | 'security' | 'feature' | 'low'

    try {
      // Enregistrer la nouvelle version dans les settings globaux
      await call('update_global_settings', {
        current_version: version,
        last_published: new Date().toISOString(),
        update_history: [
          ...(history?.slice(0, 9) || []),
          {
            version,
            published: new Date().toISOString(),
            changelog,
            severity,
          },
        ],
      })

      setPublished({
        version,
        published: new Date().toISOString(),
        changelog,
        severity,
      })

      notify('success', `Mise à jour ${version} publiée avec succès.`)

      // Réinitialiser le formulaire
      form.reset()
    } catch (error: any) {
      notify('error', `Échec de la publication : ${errMessage(error)}`)
    } finally {
      setUpdating(false)
    }
  }

  if (loading) {
    return (
      <div className="p-6 bg-[var(--bg-elevated)] rounded-lg">
        <p className="text-[12px] text-[var(--text-secondary)]">Chargement des informations de mise à jour...</p>
      </div>
    )
  }

  return (
    <div className="p-6 bg-[var(--bg-elevated)] rounded-lg">
      <Card>
        <CardTitle title="Gestion des mises à jour" subtitle="Publier de nouvelles versions de NEMESIS" icon={Rocket} />

        {/* Version publiée actuelle */}
        {published && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
            <div>
              <p className="text-[10px] text-[var(--text-secondary)] uppercase tracking-wider">Version publiée</p>
              <p className="text-[14px] font-medium" style={{ color: 'var(--success)' }}>
                {published.version}
              </p>
            </div>
            <div>
              <p className="text-[10px] text-[var(--text-secondary)] uppercase tracking-wider">Publiée le</p>
              <p className="text-[14px] font-medium">
                {new Date(published.published).toLocaleString()}
              </p>
            </div>
          </div>
        )}

        {/* Formulaire de publication */}
        {published ? null : (
          <form onSubmit={publishUpdate} className="mt-6">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
              <div>
                <label className="label">Version</label>
                <input
                  type="text"
                  name="version"
                  className="input"
                  value={published?.version || ''}
                  placeholder="ex: 1.1.1"
                  required
                />
              </div>
              <div>
                <label className="label">Niveau d'importance</label>
                <div className="grid grid-cols-2 gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant={published?.severity === 'critical' ? 'danger' : published?.severity === 'security' ? 'warning' : 'secondary'}
                    onClick={() => setPublished((prev) => ({ ...prev, severity: 'critical' }))}
                  >
                    Critique
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant={published?.severity === 'security' ? 'warning' : 'secondary'}
                    onClick={() => setPublished((prev) => ({ ...prev, severity: 'security' }))}
                  >
                    Sécurité
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant={published?.severity === 'feature' ? 'secondary' : 'secondary'}
                    onClick={() => setPublished((prev) => ({ ...prev, severity: 'feature' }))}
                  >
                    Fonctionnalité
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant={published?.severity === 'low' ? 'secondary' : 'secondary'}
                    onClick={() => setPublished((prev) => ({ ...prev, severity: 'low' }))}
                  >
                    Faible
                  </Button>
                </div>
              </div>
            </div>

            <div>
              <label className="label">Notes de version (changelog)</label>
              <textarea
                name="changelog"
                className="textarea"
                rows={3}
                placeholder="Description des nouveautés, corrections de bugs, améliorations..."
                required
              ></textarea>
            </div>

            <div className="mt-6">
              <Button type="submit" variant="primary" disabled={updating}>
                {updating ? 'Publication en cours…' : 'Publier la mise à jour'}
              </Button>
              <Button type="button" variant="ghost" onClick={() => setPublished(null)}>
                Annuler
              </Button>
            </div>
          </form>
        )}

        {/* Historique des publications */}
        {history.length > 0 && (
          <div className="mt-6">
            <p className="text-[10px] text-[var(--text-secondary)] uppercase tracking-wider mb-3">Historique des publications</p>
            <div className="space-y-3 max-h-48 overflow-y-auto">
              {history.map((h, idx) => (
                <div
                  key={idx}
                  className="flex items-center gap-3 rounded-xl px-3 py-2"
                  style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)' }}
                >
                  <span className="text-[11px] font-medium" style={{ color: 'var(--text-primary)' }}>
                    {h.version}
                  </span>
                  <span className="text-[10px] text-[var(--text-secondary)]">
                    Publiée {new Date(h.published).toLocaleDateString()}
                  </span>
                  <span className="text-[10px] ml-auto"
                    style={{ color: severityColor(h.severity) }}
                  >
                    {h.severity}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </Card>
    </div>
  )
}

function severityColor(severity: string) {
  const colors = {
    critical: 'var(--danger)',
    security: 'var(--warning)',
    feature: 'var(--info)',
    low: 'var(--success)',
  }
  return colors[severity] || 'var(--text-secondary)'
}