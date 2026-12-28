import { useCallback, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { Badge, Button, Card, CodeBlock } from '../../components/ui'
import type { Tone } from '../../components/ui'
import { formatDateTime } from '../../lib/format'
import { useAdmin } from '../context'
import { Loading, Screen, useAdminData } from '../parts'
import type { AuditEntry, TechnicalLogs } from '../types'

const TABS = [
  { id: 'audit', label: 'Actions admin' },
  { id: 'profiles', label: 'Technique : client' },
  { id: 'core', label: 'Technique : admin' },
] as const
type Tab = (typeof TABS)[number]['id']

const RESULTS: Record<string, string> = { ok: 'Réussi', success: 'Réussi', pending: 'En attente', denied: 'Refusé', failed: 'Échec', error: 'Échec' }
const ACTIONS: Record<string, string> = {
  'auth.login': 'Connexion',
  'auth.logout': 'Déconnexion',
  'auth.reauth': 'Identité confirmée',
  'auth.password_changed': 'Mot de passe changé',
  'auth.recovery': 'Récupération du compte',
  'auth.recovery_used': 'Code de récupération utilisé',
  'owner.enrollment_started': 'Création du compte commencée',
  'owner.enrollment_restarted': 'Création du compte recommencée',
  'owner.enrollment_confirm': 'Code de création vérifié',
  'owner.enrolled': 'Compte admin créé',
  'admin.ai_default_provider_changed': 'IA choisie',
  'admin.ai_provider_updated': 'Réglages IA modifiés',
  'admin.ai_key_updated': 'Clé IA enregistrée',
  'admin.ai_key_deleted': 'Clé IA retirée',
  'admin.ai_quotas_updated': 'Limites IA modifiées',
  'admin.ai_metrics_reset': 'Compteurs IA remis à zéro',
  'admin.ai_probe': 'Connexion IA testée',
  'admin.ceiling_changed': 'Limite fixée',
  'admin.ceiling_cleared': 'Limite retirée',
  'admin.profile_permission_changed': 'Autorisation d’un profil modifiée',
  'admin.profile_created': 'Profil créé',
  'admin.profile_renamed': 'Profil renommé',
  'admin.profile_deleted': 'Profil supprimé',
  'admin.secret_set': 'Secret enregistré',
  'admin.secret_deleted': 'Secret retiré',
  'admin.services_updated': 'Connexions modifiées',
  'admin.settings_updated': 'Réglages modifiés',
  'admin.updates_checked': 'Mises à jour vérifiées',
  'admin.update_downloaded': 'Mise à jour téléchargée',
  'admin.database_backup': 'Bases sauvegardées',
  'admin.database_export': 'Bases exportées',
  'admin.database_vacuum': 'Bases compactées',
  'admin.legacy_agent_import': 'Anciennes données importées',
}
const TONES: Record<string, Tone> = { ok: 'success', success: 'success', pending: 'neutral' }

export function JournalScreen() {
  const [tab, setTab] = useState<Tab>('audit')
  const load = useCallback(
    async (run: ReturnType<typeof useAdmin>['run']) =>
      tab === 'audit'
        ? { tab, entries: (await run<{ entries: AuditEntry[] }>('list_audit', 200)).entries, lines: [] as string[] }
        : { tab, entries: [] as AuditEntry[], lines: (await run<TechnicalLogs>('list_technical_logs', 300, tab)).lines },
    [tab]
  )
  const { data, error, reload } = useAdminData(load)
  const current = data?.tab === tab ? data : null
  return (
    <Screen title="Journal" subtitle="Qui a fait quoi, et les messages techniques." action={<Button icon={RefreshCw} onClick={() => void reload()}>Actualiser</Button>}>
      <div className="flex flex-wrap gap-1" role="group" aria-label="Journal affiché">
        {TABS.map((item) => (
          <button key={item.id} type="button" className={`tab ${item.id === tab ? 'tab-active' : ''}`} aria-pressed={item.id === tab} onClick={() => setTab(item.id)}>{item.label}</button>
        ))}
      </div>
      {!current ? (
        <Loading error={error} onRetry={() => void reload()} />
      ) : tab === 'audit' ? (
        <Card>
          {current.entries.length === 0 ? 'Aucune action enregistrée.' : (
            <div className="table-wrap">
              <table className="table">
                <thead><tr><th>Date</th><th>Action</th><th>Élément</th><th>Résultat</th></tr></thead>
                <tbody>
                  {current.entries.map((entry) => {
                    const tone = TONES[entry.result || 'ok'] || 'danger'
                    return (
                      <tr key={entry.id}>
                        <td className="whitespace-nowrap">{formatDateTime(entry.created_at)}</td>
                        <td title={entry.action}>{ACTIONS[entry.action] || entry.action}</td>
                        <td className="break-all">{entry.target || '—'}</td>
                        <td><Badge tone={tone}>{RESULTS[entry.result || 'ok'] || entry.result}</Badge></td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      ) : current.lines.length === 0 ? (
        <Card>Aucun message technique.</Card>
      ) : (
        <CodeBlock className="max-h-[65vh] overflow-y-auto">{current.lines.join('\n')}</CodeBlock>
      )}
    </Screen>
  )
}
