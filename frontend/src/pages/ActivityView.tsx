import React, { useCallback, useEffect, useState } from 'react'
import { CheckCircle2, Clock, RefreshCw, RotateCcw, XCircle } from 'lucide-react'
import { dispatchTask, fetchActivity } from '../lib/api'
import type { ActivityLogEntry, TaskRecord } from '../types/nemesis'
import { StatePanel } from '../components/StatePanel'

interface ActivityViewProps {
  onSessionExpired: () => void
}

const FILTERS = [
  { id: 'all', label: 'Toutes' },
  { id: 'pending_agent', label: 'En attente (PC)' },
  { id: 'completed', label: 'Terminées' },
  { id: 'failed', label: 'Erreurs' },
]

export const ActivityView: React.FC<ActivityViewProps> = ({ onSessionExpired }) => {
  const [filter, setFilter] = useState('all')
  const [tasks, setTasks] = useState<TaskRecord[]>([])
  const [logs, setLogs] = useState<ActivityLogEntry[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [undoFeedback, setUndoFeedback] = useState<string | null>(null)

  const loadActivity = useCallback(async () => {
    setError(null)
    try {
      const data = await fetchActivity(filter)
      setTasks(data.tasks)
      setLogs(data.logs)
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Erreur inconnue'
      if (msg === 'SESSION_EXPIRED') {
        onSessionExpired()
        return
      }
      setError(msg === 'Failed to fetch' ? 'Hub Cloud inaccessible.' : msg)
    } finally {
      setLoading(false)
    }
  }, [filter, onSessionExpired])

  useEffect(() => {
    setLoading(true)
    void loadActivity()
  }, [loadActivity])

  const handleUndoBatch = async (batchId: string, agentId: string) => {
    setUndoFeedback(null)
    try {
      const res = await dispatchTask('undo_batch', { batch_id: batchId }, agentId)
      setUndoFeedback(`Annulation du lot ${batchId} mise en file (${res.task_id}).`)
      await loadActivity()
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Erreur'
      setUndoFeedback(`Échec annulation : ${msg}`)
    }
  }

  const parseResult = (raw: string | null): Record<string, unknown> | null => {
    if (!raw) return null
    try {
      return JSON.parse(raw) as Record<string, unknown>
    } catch {
      return null
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-1">
          {FILTERS.map((f) => (
            <button
              key={f.id}
              type="button"
              onClick={() => setFilter(f.id)}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                filter === f.id
                  ? 'bg-gradient-to-r from-violet-600 to-blue-600 text-white'
                  : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>

        <button
          type="button"
          onClick={() => void loadActivity()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:border-[var(--border-strong)]"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Actualiser
        </button>
      </div>

      {undoFeedback && (
        <div className="rounded-lg border border-violet-500/30 bg-violet-500/10 px-4 py-2.5 font-mono-code text-xs text-violet-400">
          {undoFeedback}
        </div>
      )}

      {loading ? (
        <StatePanel
          variant="loading"
          title="Chargement du centre d’activités..."
          description="Lecture des tâches et journaux depuis la base D1."
        />
      ) : error ? (
        <StatePanel
          variant="error"
          title="Erreur de chargement"
          description={error}
          actionLabel="Réessayer"
          onAction={() => void loadActivity()}
        />
      ) : tasks.length === 0 && logs.length === 0 ? (
        <StatePanel
          variant="empty"
          title="Aucune activité enregistrée"
          description="Lance une simulation ou un classement depuis le Tableau de bord pour voir l’historique ici."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-5">
          {/* Tâches */}
          <div className="space-y-3 lg:col-span-3">
            <h2 className="text-sm font-semibold text-[var(--text-primary)]">
              Tâches ({tasks.length})
            </h2>
            {tasks.length === 0 ? (
              <p className="text-xs text-[var(--text-secondary)]">
                Aucune tâche pour ce filtre.
              </p>
            ) : (
              tasks.map((task) => {
                const parsed = parseResult(task.result_json)
                const batchId =
                  parsed && typeof parsed.batch_id === 'string' ? parsed.batch_id : null
                const canUndo =
                  task.action === 'sort_downloads' &&
                  task.status === 'completed' &&
                  batchId !== null &&
                  parsed?.dry_run === false

                return (
                  <div
                    key={task.task_id}
                    className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        {task.status === 'completed' ? (
                          <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                        ) : task.status === 'pending_agent' ? (
                          <Clock className="h-4 w-4 text-amber-500" />
                        ) : (
                          <XCircle className="h-4 w-4 text-red-500" />
                        )}
                        <span className="font-semibold text-[var(--text-primary)]">
                          {task.action}
                        </span>
                        <span className="font-mono-code text-[11px] text-[var(--text-secondary)]">
                          {task.task_id}
                        </span>
                      </div>

                      <span className="font-mono-code text-[11px] text-[var(--text-secondary)]">
                        {new Date(task.created_at).toLocaleString('fr-FR')}
                      </span>
                    </div>

                    {parsed && (
                      <div className="mt-2.5 rounded-lg bg-[var(--bg-elevated)] p-2.5 font-mono-code text-[11px] text-[var(--text-secondary)] overflow-x-auto">
                        {typeof parsed.total_processed === 'number' ? (
                          <div className="space-y-1 text-[var(--text-primary)]">
                            <div>
                              Mode : {parsed.dry_run ? 'Simulation' : 'Réel'} • Traités :{' '}
                              {String(parsed.total_processed)} • Déplacés :{' '}
                              {String(parsed.moved_count)} • Doublons :{' '}
                              {String(parsed.duplicates_detected)}
                            </div>
                            {typeof parsed.report_path === 'string' && (
                              <div className="text-[10px] text-[var(--text-secondary)]">
                                Rapport : {parsed.report_path}
                              </div>
                            )}
                          </div>
                        ) : (
                          <pre className="whitespace-pre-wrap">{JSON.stringify(parsed, null, 2)}</pre>
                        )}
                      </div>
                    )}

                    {canUndo && batchId && (
                      <div className="mt-3 flex justify-end">
                        <button
                          type="button"
                          onClick={() => void handleUndoBatch(batchId, task.agent_id)}
                          className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1 text-[11px] font-medium text-[var(--text-primary)] hover:border-violet-500/50"
                        >
                          <RotateCcw className="h-3 w-3" />
                          Annuler ce lot ({batchId})
                        </button>
                      </div>
                    )}
                  </div>
                )
              })
            )}
          </div>

          {/* Journaux d'audit */}
          <div className="space-y-3 lg:col-span-2">
            <h2 className="text-sm font-semibold text-[var(--text-primary)]">
              Journaux synchronisés ({logs.length})
            </h2>
            <div className="space-y-2">
              {logs.map((log) => (
                <div
                  key={log.id}
                  className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono-code text-[10px] uppercase text-violet-500">
                      {log.source} • {log.level}
                    </span>
                    <span className="font-mono-code text-[10px] text-[var(--text-secondary)]">
                      {new Date(log.created_at).toLocaleTimeString('fr-FR')}
                    </span>
                  </div>
                  <p className="mt-1 text-[var(--text-primary)]">{log.message}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
