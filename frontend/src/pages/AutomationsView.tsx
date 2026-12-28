import React, { useCallback, useEffect, useState } from 'react'
import {
  Bot,
  Copy,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Trash2,
} from 'lucide-react'
import {
  deleteAutomation,
  fetchAgents,
  fetchAutomations,
  getHubUrl,
  runAutomation,
  setAutomationAgent,
  toggleAutomation,
} from '../lib/api'
import type { AgentRecord, AutomationRecord, NavTab } from '../types/nemesis'
import { AgentSelect } from '../components/AgentSelect'
import { StatePanel } from '../components/StatePanel'

interface AutomationsViewProps {
  onSessionExpired: () => void
  onNavigate: (tab: NavTab) => void
}

export const AutomationsView: React.FC<AutomationsViewProps> = ({
  onSessionExpired,
  onNavigate,
}) => {
  const [items, setItems] = useState<AutomationRecord[]>([])
  const [agents, setAgents] = useState<AgentRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<string | null>(null)

  const loadAutomations = useCallback(async () => {
    setError(null)
    try {
      const [list, pcs] = await Promise.all([fetchAutomations(), fetchAgents()])
      setItems(list)
      setAgents(pcs)
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Erreur'
      if (msg === 'SESSION_EXPIRED') {
        onSessionExpired()
        return
      }
      setError(msg === 'Failed to fetch' ? 'Hub Cloud inaccessible.' : msg)
    } finally {
      setLoading(false)
    }
  }, [onSessionExpired])

  useEffect(() => {
    void loadAutomations()
  }, [loadAutomations])

  const handleToggle = async (item: AutomationRecord) => {
    try {
      await toggleAutomation(item.id, item.enabled !== 1)
      await loadAutomations()
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : 'Erreur')
    }
  }

  const handleAgent = async (item: AutomationRecord, agentId: string) => {
    try {
      await setAutomationAgent(item.id, agentId)
      await loadAutomations()
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : 'Erreur')
    }
  }

  const handleRun = async (item: AutomationRecord) => {
    setFeedback(null)
    try {
      const res = await runAutomation(item.id)
      setFeedback(
        res.task_id
          ? `Automatisation '${item.name}' mise en file (${res.task_id}).`
          : `Automatisation '${item.name}' exécutée.`
      )
      await loadAutomations()
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : 'Erreur')
    }
  }

  const handleDelete = async (id: string) => {
    try {
      await deleteAutomation(id)
      setConfirmDeleteId(null)
      setFeedback('Automatisation supprimée.')
      await loadAutomations()
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : 'Erreur')
    }
  }

  const copyWebhook = async (id: string) => {
    const url = `${getHubUrl()}/api/webhooks/activepieces/${id}`
    await navigator.clipboard.writeText(url)
    setFeedback(`Webhook Activepieces copié : ${url}`)
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-[var(--text-primary)]">
            Robots & Automatisations ({items.length})
          </h2>
          <p className="text-xs text-[var(--text-secondary)]">
            Gère tes automatisations locales et cloud, ou déclenche-les via Activepieces.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void loadAutomations()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:border-[var(--border-strong)]"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Actualiser
          </button>

          <button
            type="button"
            onClick={() => onNavigate('workflows')}
            className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-violet-600 to-blue-600 px-3.5 py-1.5 text-xs font-medium text-white hover:opacity-90"
          >
            <Plus className="h-3.5 w-3.5" />
            Créer un workflow
          </button>
        </div>
      </div>

      {feedback && (
        <div className="rounded-lg border border-violet-500/30 bg-violet-500/10 px-4 py-2.5 font-mono-code text-xs text-violet-400">
          {feedback}
        </div>
      )}

      {loading ? (
        <StatePanel
          variant="loading"
          title="Chargement des automatisations..."
          description="Lecture depuis la base D1."
        />
      ) : error ? (
        <StatePanel
          variant="error"
          title="Erreur de chargement"
          description={error}
          actionLabel="Réessayer"
          onAction={() => void loadAutomations()}
        />
      ) : items.length === 0 ? (
        <StatePanel
          variant="empty"
          title="Aucune automatisation enregistrée"
          description="Crée ton premier robot depuis le Créateur de workflows ou via l’Assistant IA."
          actionLabel="Ouvrir le créateur de workflows"
          onAction={() => onNavigate('workflows')}
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {items.map((item) => {
            const isActive = item.enabled === 1
            return (
              <div
                key={item.id}
                className="flex flex-col justify-between rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5"
              >
                <div>
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-center gap-2.5">
                      <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-violet-500/10 text-violet-500">
                        <Bot className="h-4 w-4" />
                      </div>
                      <div>
                        <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                          {item.name}
                        </h3>
                        <span className="font-mono-code text-[11px] text-[var(--text-secondary)]">
                          {item.target === 'agent' ? 'Agent PC' : 'Cloud'} • {item.action}
                        </span>
                      </div>
                    </div>

                    <span
                      className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                        isActive
                          ? 'bg-emerald-500/10 text-emerald-500'
                          : 'bg-zinc-500/15 text-zinc-400'
                      }`}
                    >
                      {isActive ? 'Active' : 'En pause'}
                    </span>
                  </div>

                  <p className="mt-3 text-xs text-[var(--text-secondary)]">
                    {item.description || 'Aucune description.'}
                  </p>

                  {item.target === 'agent' && agents.length > 0 && (
                    <div className="mt-3">
                      <AgentSelect
                        agents={agents}
                        value={item.agent_id ?? ''}
                        onChange={(id) => void handleAgent(item, id)}
                        label={`PC pour ${item.name}`}
                      />
                    </div>
                  )}

                  <div className="mt-3 font-mono-code text-[11px] text-[var(--text-secondary)]">
                    Dernière exécution :{' '}
                    {item.last_run_at
                      ? new Date(item.last_run_at).toLocaleString('fr-FR')
                      : 'Jamais'}
                  </div>
                </div>

                <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-subtle)] pt-3">
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => void handleRun(item)}
                      className="inline-flex items-center gap-1 rounded-md bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:border-violet-500/50"
                    >
                      <Play className="h-3 w-3 text-violet-500" />
                      Exécuter
                    </button>

                    <button
                      type="button"
                      onClick={() => void handleToggle(item)}
                      className="inline-flex items-center gap-1 rounded-md bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                    >
                      {isActive ? (
                        <>
                          <Pause className="h-3 w-3" />
                          Pause
                        </>
                      ) : (
                        <>
                          <Play className="h-3 w-3" />
                          Activer
                        </>
                      )}
                    </button>

                    <button
                      type="button"
                      onClick={() => void copyWebhook(item.id)}
                      className="inline-flex items-center gap-1 rounded-md bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                      title="Copier l'URL Webhook Activepieces"
                    >
                      <Copy className="h-3 w-3" />
                      Webhook
                    </button>
                  </div>

                  {confirmDeleteId === item.id ? (
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteId(null)}
                        className="rounded px-2 py-1 text-[11px] text-[var(--text-secondary)]"
                      >
                        Annuler
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleDelete(item.id)}
                        className="rounded bg-red-600 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-red-500"
                      >
                        Confirmer
                      </button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setConfirmDeleteId(item.id)}
                      className="rounded-md p-1.5 text-[var(--text-secondary)] hover:bg-red-500/10 hover:text-red-500"
                      title="Supprimer"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
