import React from 'react'
import { ArrowRight, CheckCircle2, Clock } from 'lucide-react'
import type { NavTab, SystemHealth } from '../types/nemesis'
import { StatePanel } from '../components/StatePanel'

interface ModulePlaceholderProps {
  title: string
  stage: string
  description: string
  capabilities: string[]
  health: SystemHealth
  onNavigate: (tab: NavTab) => void
  onRetryConnection: () => void
}

export const ModulePlaceholder: React.FC<ModulePlaceholderProps> = ({
  title,
  stage,
  description,
  capabilities,
  health,
  onNavigate,
  onRetryConnection,
}) => {
  const isOffline = health.cloud === 'offline'

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-violet-500/30 bg-violet-500/10 px-2.5 py-0.5 font-mono-code text-[11px] font-medium text-violet-600 dark:text-violet-300">
              <Clock className="h-3 w-3" />
              Planifié : {stage}
            </span>
            <h2 className="mt-2 text-lg font-semibold text-[var(--text-primary)]">{title}</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">{description}</p>
          </div>
        </div>

        <div className="mt-5 grid gap-2.5 sm:grid-cols-2">
          {capabilities.map((cap) => (
            <div
              key={cap}
              className="flex items-start gap-2.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/60 p-3 text-xs text-[var(--text-primary)]"
            >
              <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-violet-500" />
              <span>{cap}</span>
            </div>
          ))}
        </div>
      </div>

      <StatePanel
        variant={isOffline ? 'offline' : 'empty'}
        title={
          isOffline
            ? 'Hub Cloud non connecté'
            : `Module prêt pour l’implémentation (${stage})`
        }
        description={
          isOffline
            ? `Aucune réponse détectée sur ${health.hubUrl}. Le backend sera déployé à l’Étape 4 ; en attendant, aucune donnée fictive n’est affichée.`
            : 'Le Hub répond, mais ce module fonctionnel sera activé à la prochaine étape du plan.'
        }
        actionLabel={isOffline ? 'Tester la connexion' : 'Ouvrir les Paramètres'}
        onAction={isOffline ? onRetryConnection : () => onNavigate('settings')}
      />

      <div className="flex justify-end">
        <button
          type="button"
          onClick={() => onNavigate('settings')}
          className="inline-flex items-center gap-2 text-xs font-medium text-[var(--text-secondary)] transition-colors hover:text-[var(--text-primary)]"
        >
          Configurer l’apparence et l’URL du Hub
          <ArrowRight className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  )
}
