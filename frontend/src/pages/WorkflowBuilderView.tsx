import React, { useState } from 'react'
import {
  ArrowRight,
  CheckCircle2,
  Cpu,
  Filter,
  GitBranch,
  Loader2,
  Save,
  Zap,
} from 'lucide-react'
import { createAutomation } from '../lib/api'
import type { NavTab } from '../types/nemesis'

interface WorkflowBuilderViewProps {
  onSessionExpired: () => void
  onNavigate: (tab: NavTab) => void
}

type TriggerKind = 'manual' | 'cron' | 'activepieces'
type ActionKind =
  | 'sort_downloads'
  | 'scan_folder'
  | 'process_pdf'
  | 'process_excel'
  | 'undo_batch'
  | 'ping'

export const WorkflowBuilderView: React.FC<WorkflowBuilderViewProps> = ({
  onSessionExpired,
  onNavigate,
}) => {
  const [name, setName] = useState('Classement Téléchargements')
  const [description, setDescription] = useState(
    'Classe automatiquement les nouveaux fichiers par catégorie sans écrasement.'
  )
  const [trigger, setTrigger] = useState<TriggerKind>('manual')
  const [cronExpr, setCronExpr] = useState('0 * * * *')
  const [dryRun, setDryRun] = useState(true)
  const [detectDuplicates, setDetectDuplicates] = useState(true)
  const [action, setAction] = useState<ActionKind>('sort_downloads')
  const [saving, setSaving] = useState(false)
  const [feedback, setFeedback] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    setFeedback(null)
    setError(null)
    try {
      const res = await createAutomation({
        name,
        description,
        target: 'agent',
        action,
        payload: {
          dry_run: dryRun,
          detect_duplicates: detectDuplicates,
          clean_names: true,
        },
        cron_expr: trigger === 'cron' ? cronExpr : null,
      })
      setFeedback(`Workflow enregistré (${res.id}).`)
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Erreur'
      if (msg === 'SESSION_EXPIRED') {
        onSessionExpired()
        return
      }
      setError(msg)
    } finally {
      setSaving(false)
    }
  }

  const triggerLabel =
    trigger === 'manual'
      ? 'Déclenchement manuel / Interface'
      : trigger === 'cron'
        ? `Planifié (${cronExpr})`
        : 'Webhook Activepieces Cloud'

  const actionLabel: Record<ActionKind, string> = {
    sort_downloads: 'Classer les Téléchargements',
    scan_folder: 'Analyser le dossier (lecture seule)',
    process_pdf: 'Extraire texte & métadonnées PDF',
    process_excel: 'Analyser un classeur Excel (.xlsx)',
    undo_batch: 'Annuler le dernier lot',
    ping: 'Vérifier la présence du PC',
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      {/* Pipeline visuel */}
      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 sm:p-6">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
              <GitBranch className="h-4 w-4 text-violet-500" />
              Pipeline visuel du workflow
            </h2>
            <p className="mt-1 text-xs text-[var(--text-secondary)]">
              Déclencheur → Condition → Action Agent → Résultat audité
            </p>
          </div>
        </div>

        <div className="mt-6 flex flex-col items-stretch gap-3 lg:flex-row lg:items-center">
          <div className="flex-1 rounded-xl border border-violet-500/30 bg-violet-500/10 p-4">
            <div className="flex items-center gap-2 text-xs font-semibold text-violet-500">
              <Zap className="h-4 w-4" />
              1. Déclencheur
            </div>
            <p className="mt-1.5 text-xs text-[var(--text-primary)]">{triggerLabel}</p>
          </div>

          <ArrowRight className="mx-auto h-4 w-4 shrink-0 rotate-90 text-[var(--text-secondary)] lg:rotate-0" />

          <div className="flex-1 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-4">
            <div className="flex items-center gap-2 text-xs font-semibold text-blue-500">
              <Filter className="h-4 w-4" />
              2. Condition & Sécurité
            </div>
            <p className="mt-1.5 text-xs text-[var(--text-primary)]">
              {dryRun ? 'Mode Simulation (Dry-Run)' : 'Exécution réelle'} •{' '}
              {detectDuplicates ? 'Doublons SHA-256' : 'Sans détection doublons'}
            </p>
          </div>

          <ArrowRight className="mx-auto h-4 w-4 shrink-0 rotate-90 text-[var(--text-secondary)] lg:rotate-0" />

          <div className="flex-1 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-4">
            <div className="flex items-center gap-2 text-xs font-semibold text-amber-500">
              <Cpu className="h-4 w-4" />
              3. Action (Agent PC)
            </div>
            <p className="mt-1.5 text-xs text-[var(--text-primary)]">{actionLabel[action]}</p>
          </div>

          <ArrowRight className="mx-auto h-4 w-4 shrink-0 rotate-90 text-[var(--text-secondary)] lg:rotate-0" />

          <div className="flex-1 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4">
            <div className="flex items-center gap-2 text-xs font-semibold text-emerald-500">
              <CheckCircle2 className="h-4 w-4" />
              4. Résultat
            </div>
            <p className="mt-1.5 text-xs text-[var(--text-primary)]">
              Rapport Markdown + Journal D1
            </p>
          </div>
        </div>
      </div>

      {/* Formulaire de configuration */}
      <form
        onSubmit={handleSave}
        className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 sm:p-6 space-y-5"
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-medium text-[var(--text-secondary)]">
              Nom du workflow
            </label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-xs text-[var(--text-primary)] outline-none focus:border-violet-500"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-[var(--text-secondary)]">
              Déclencheur
            </label>
            <select
              value={trigger}
              onChange={(e) => setTrigger(e.target.value as TriggerKind)}
              className="mt-1.5 w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-xs text-[var(--text-primary)] outline-none focus:border-violet-500"
            >
              <option value="manual">Manuel (Interface / API)</option>
              <option value="cron">Planifié (Cron Hub Cloud)</option>
              <option value="activepieces">Webhook Activepieces Cloud</option>
            </select>
          </div>
        </div>

        {trigger === 'cron' && (
          <div>
            <label className="block text-xs font-medium text-[var(--text-secondary)]">
              Expression Cron (ex. <span className="font-mono-code">0 * * * *</span> pour chaque heure)
            </label>
            <input
              type="text"
              value={cronExpr}
              onChange={(e) => setCronExpr(e.target.value)}
              className="mt-1.5 w-full max-w-xs rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 font-mono-code text-xs text-[var(--text-primary)] outline-none focus:border-violet-500"
            />
          </div>
        )}

        <div>
          <label className="block text-xs font-medium text-[var(--text-secondary)]">
            Description
          </label>
          <input
            type="text"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-xs text-[var(--text-primary)] outline-none focus:border-violet-500"
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-medium text-[var(--text-secondary)]">
              Action autorisée sur le PC
            </label>
            <select
              value={action}
              onChange={(e) => setAction(e.target.value as ActionKind)}
              className="mt-1.5 w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-xs text-[var(--text-primary)] outline-none focus:border-violet-500"
            >
              <option value="sort_downloads">Classer les Téléchargements</option>
              <option value="scan_folder">Analyser le dossier</option>
              <option value="process_pdf">Extraire texte & métadonnées PDF</option>
              <option value="process_excel">Analyser un classeur Excel (.xlsx)</option>
              <option value="undo_batch">Annuler le dernier lot</option>
              <option value="ping">Ping Agent PC</option>
            </select>
          </div>

          <div className="flex flex-col justify-end gap-2.5">
            <label className="flex items-center gap-2 text-xs text-[var(--text-primary)]">
              <input
                type="checkbox"
                checked={dryRun}
                onChange={(e) => setDryRun(e.target.checked)}
                className="rounded border-[var(--border-strong)] accent-violet-600"
              />
              Activer le mode Simulation (Dry-Run) par sécurité
            </label>
            <label className="flex items-center gap-2 text-xs text-[var(--text-primary)]">
              <input
                type="checkbox"
                checked={detectDuplicates}
                onChange={(e) => setDetectDuplicates(e.target.checked)}
                className="rounded border-[var(--border-strong)] accent-violet-600"
              />
              Isoler les doublons SHA-256 dans Doublons/
            </label>
          </div>
        </div>

        {error && <p className="text-xs text-red-500">{error}</p>}
        {feedback && (
          <div className="flex items-center justify-between rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-500">
            <span>{feedback}</span>
            <button
              type="button"
              onClick={() => onNavigate('automations')}
              className="font-semibold underline"
            >
              Voir mes automatisations
            </button>
          </div>
        )}

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 rounded-lg bg-gradient-to-r from-violet-600 to-blue-600 px-4 py-2 text-xs font-semibold text-white hover:opacity-90 disabled:opacity-50"
          >
            {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
            Enregistrer l’automatisation
          </button>
        </div>
      </form>
    </div>
  )
}
