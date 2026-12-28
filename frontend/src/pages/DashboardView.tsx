import React, { useCallback, useEffect, useState } from 'react'
import {
  Activity,
  Bot,
  CheckCircle2,
  FolderSync,
  Play,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Sparkles,
} from 'lucide-react'
import { dispatchTask, fetchAgents, fetchDashboardSummary } from '../lib/api'
import type { AgentRecord, DashboardSummary, NavTab } from '../types/nemesis'
import { AgentSelect } from '../components/AgentSelect'
import { StatePanel } from '../components/StatePanel'
import { StatusBadge } from '../components/StatusBadge'

interface DashboardViewProps {
  onSessionExpired: () => void
  onNavigate: (tab: NavTab) => void
}

export const DashboardView: React.FC<DashboardViewProps> = ({
  onSessionExpired,
  onNavigate,
}) => {
  const [summary, setSummary] = useState<DashboardSummary | null>(null)
  const [agents, setAgents] = useState<AgentRecord[]>([])
  const [agentId, setAgentId] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [actionBusy, setActionBusy] = useState<string | null>(null)
  const [actionFeedback, setActionFeedback] = useState<string | null>(null)
  const [confirmSortReal, setConfirmSortReal] = useState(false)

  const loadData = useCallback(async () => {
    setError(null)
    try {
      const [data, pcs] = await Promise.all([fetchDashboardSummary(), fetchAgents()])
      setSummary(data)
      setAgents(pcs)
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Erreur inconnue'
      if (msg === 'SESSION_EXPIRED') {
        onSessionExpired()
        return
      }
      setError(
        msg === 'Failed to fetch'
          ? 'Le Hub Cloud est inaccessible. Vérifie qu’il est démarré.'
          : msg
      )
    } finally {
      setLoading(false)
    }
  }, [onSessionExpired])

  useEffect(() => {
    void loadData()
  }, [loadData])

  const triggerAgentAction = async (
    action: 'ping' | 'sort_downloads' | 'undo_batch',
    payload: Record<string, unknown> = {},
    label: string
  ) => {
    setActionBusy(action)
    setActionFeedback(null)
    setConfirmSortReal(false)
    try {
      const res = await dispatchTask(action, payload, agentId)
      setActionFeedback(`${label} mise en file (${res.task_id}).`)
      await loadData()
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Erreur'
      if (msg === 'SESSION_EXPIRED') {
        onSessionExpired()
        return
      }
      setActionFeedback(`Échec : ${msg}`)
    } finally {
      setActionBusy(null)
    }
  }

  if (loading) {
    return (
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <div
              key={i}
              className="h-28 animate-pulse rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)]"
            />
          ))}
        </div>
        <StatePanel
          variant="loading"
          title="Chargement du tableau de bord..."
          description="Récupération des métriques et de l’état du Hub Cloud."
        />
      </div>
    )
  }

  if (error || !summary) {
    return (
      <div className="mx-auto max-w-4xl">
        <StatePanel
          variant="error"
          title="Impossible de charger le tableau de bord"
          description={error || 'Données indisponibles.'}
          actionLabel="Réessayer"
          onAction={() => {
            setLoading(true)
            void loadData()
          }}
        />
      </div>
    )
  }

  const maxCount = Math.max(1, ...summary.activitySeries.map((d) => d.count))

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      {/* Barre d'état et rafraîchissement */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <StatusBadge label="Hub Cloud" state="online" />
          <StatusBadge
            label="Agent PC Windows"
            state={summary.connections.agentOnline ? 'online' : 'offline'}
          />
          {summary.tasks.pendingAgent > 0 && (
            <span className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 font-mono-code text-[11px] text-amber-500">
              {summary.tasks.pendingAgent} tâche(s) en attente du PC
            </span>
          )}
        </div>

        <button
          type="button"
          onClick={() => void loadData()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] transition-colors hover:border-[var(--border-strong)]"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Actualiser
        </button>
      </div>

      {/* 4 Cartes KPI */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span>Automatisations</span>
            <Bot className="h-4 w-4 text-violet-500" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-[var(--text-primary)]">
            {summary.automations.total}
          </div>
          <div className="mt-1 text-[11px] text-[var(--text-secondary)]">
            {summary.automations.active} active(s) • {summary.automations.paused} en pause
          </div>
        </div>

        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span>Tâches exécutées</span>
            <Activity className="h-4 w-4 text-blue-500" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-[var(--text-primary)]">
            {summary.tasks.executed}
          </div>
          <div className="mt-1 text-[11px] text-[var(--text-secondary)]">
            {summary.tasks.completed} terminée(s)
          </div>
        </div>

        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span>Taux de réussite</span>
            <CheckCircle2 className="h-4 w-4 text-emerald-500" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-[var(--text-primary)]">
            {summary.tasks.successRate}%
          </div>
          <div className="mt-1 text-[11px] text-[var(--text-secondary)]">
            Basé sur l’historique réel
          </div>
        </div>

        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span>File hors-ligne PC</span>
            <FolderSync className="h-4 w-4 text-amber-500" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-[var(--text-primary)]">
            {summary.tasks.pendingAgent}
          </div>
          <div className="mt-1 text-[11px] text-[var(--text-secondary)]">
            {summary.connections.agentOnline
              ? 'Traitement imminent'
              : 'Sera traité au retour du PC'}
          </div>
        </div>
      </div>

      {/* Contrôle rapide du 1er Robot : Classement des Téléchargements */}
      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
              <Sparkles className="h-4 w-4 text-violet-500" />
              Robot 1 — Classement intelligent des Téléchargements
            </h2>
            <p className="mt-1 text-xs text-[var(--text-secondary)]">
              {summary.connections.agentOnline
                ? 'L’agent PC est en ligne : la tâche démarrera dans les secondes suivantes.'
                : 'Le PC est hors ligne : la tâche sera mise en file et exécutée dès son démarrage.'}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {agents.filter((a) => !a.revoked_at).length > 1 && (
              <AgentSelect agents={agents} value={agentId} onChange={setAgentId} label="PC qui doit agir" />
            )}
            <button
              type="button"
              disabled={actionBusy !== null}
              onClick={() =>
                void triggerAgentAction(
                  'sort_downloads',
                  { dry_run: true },
                  'Simulation de classement'
                )
              }
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-xs font-medium text-[var(--text-primary)] transition-colors hover:border-violet-500/50 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5 text-violet-500" />
              Simuler le classement
            </button>

            <button
              type="button"
              disabled={actionBusy !== null}
              onClick={() => setConfirmSortReal(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-violet-600 to-blue-600 px-3.5 py-2 text-xs font-medium text-white transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              <FolderSync className="h-3.5 w-3.5" />
              Classer maintenant
            </button>

            <button
              type="button"
              disabled={actionBusy !== null}
              onClick={() => void triggerAgentAction('undo_batch', {}, 'Annulation du dernier lot')}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-xs font-medium text-[var(--text-secondary)] transition-colors hover:text-[var(--text-primary)] disabled:opacity-50"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Annuler dernier lot
            </button>

            <button
              type="button"
              disabled={actionBusy !== null}
              onClick={() => void triggerAgentAction('ping', {}, 'Ping Agent')}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-xs font-medium text-[var(--text-secondary)] transition-colors hover:text-[var(--text-primary)] disabled:opacity-50"
            >
              Ping PC
            </button>
          </div>
        </div>

        {confirmSortReal && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs">
            <div className="flex items-center gap-2 text-amber-600 dark:text-amber-300">
              <ShieldAlert className="h-4 w-4 shrink-0" />
              <span>
                Confirmer le déplacement réel des fichiers dans votre dossier Téléchargements ?
                (Réversible via « Annuler », aucun fichier supprimé.)
              </span>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setConfirmSortReal(false)}
                className="rounded-md px-2.5 py-1 text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)]"
              >
                Annuler
              </button>
              <button
                type="button"
                onClick={() =>
                  void triggerAgentAction(
                    'sort_downloads',
                    { dry_run: false },
                    'Classement réel'
                  )
                }
                className="rounded-md bg-amber-600 px-3 py-1 font-medium text-white hover:bg-amber-500"
              >
                Confirmer
              </button>
            </div>
          </div>
        )}

        {actionFeedback && (
          <p className="mt-3 font-mono-code text-xs text-violet-500 dark:text-violet-400">
            {actionFeedback}
          </p>
        )}
      </div>

      {/* Graphique d'activité + Dernières activités */}
      <div className="grid gap-6 lg:grid-cols-5">
        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 lg:col-span-3">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                Activité des 7 derniers jours
              </h2>
              <p className="text-xs text-[var(--text-secondary)]">
                Événements enregistrés (Cloud + Agent Windows)
              </p>
            </div>
          </div>

          {summary.activitySeries.length === 0 ? (
            <div className="mt-8 flex h-44 items-center justify-center rounded-lg border border-dashed border-[var(--border-subtle)] text-xs text-[var(--text-secondary)]">
              Aucune activité enregistrée pour le moment.
            </div>
          ) : (
            <div className="mt-6 flex h-44 items-end gap-3 px-2">
              {summary.activitySeries.map((point) => {
                const heightPct = Math.max(8, Math.round((point.count / maxCount) * 100))
                return (
                  <div key={point.day} className="flex flex-1 flex-col items-center gap-2">
                    <span className="font-mono-code text-[11px] text-[var(--text-secondary)]">
                      {point.count}
                    </span>
                    <div className="flex h-32 w-full items-end rounded-md bg-[var(--bg-elevated)]/60 p-1">
                      <div
                        className="w-full rounded-sm bg-gradient-to-t from-violet-600 to-blue-500 transition-all duration-300"
                        style={{ height: `${heightPct}%` }}
                        title={`${point.day} : ${point.count} événement(s)`}
                      />
                    </div>
                    <span className="font-mono-code text-[10px] text-[var(--text-secondary)]">
                      {point.day.slice(5)}
                    </span>
                  </div>
                )
              })}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 lg:col-span-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[var(--text-primary)]">
              Dernières activités
            </h2>
            <button
              type="button"
              onClick={() => onNavigate('activity')}
              className="text-xs font-medium text-violet-500 hover:underline"
            >
              Tout voir
            </button>
          </div>

          {summary.recentActivity.length === 0 ? (
            <p className="mt-6 text-xs text-[var(--text-secondary)]">
              Aucun journal synchronisé pour l’instant.
            </p>
          ) : (
            <ul className="mt-4 space-y-2.5">
              {summary.recentActivity.map((log) => (
                <li
                  key={log.id}
                  className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/50 p-2.5 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono-code text-[10px] uppercase text-violet-500">
                      {log.source} • {log.event_type}
                    </span>
                    <span className="font-mono-code text-[10px] text-[var(--text-secondary)]">
                      {new Date(log.created_at).toLocaleTimeString('fr-FR')}
                    </span>
                  </div>
                  <p className="mt-1 text-[var(--text-primary)]">{log.message}</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  )
}
