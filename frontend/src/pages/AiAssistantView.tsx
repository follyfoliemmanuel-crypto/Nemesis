import React, { useEffect, useState } from 'react'
import { AlertCircle, CheckCircle2, Loader2, Plus, Shield, Sparkles } from 'lucide-react'
import { createAutomation, fetchAiStatus, generateWorkflowWithAi } from '../lib/api'
import type { AiStatus, AiWorkflowProposal, NavTab } from '../types/nemesis'

interface AiAssistantViewProps {
  onSessionExpired: () => void
  onNavigate: (tab: NavTab) => void
}

export const AiAssistantView: React.FC<AiAssistantViewProps> = ({
  onSessionExpired,
  onNavigate,
}) => {
  const [status, setStatus] = useState<AiStatus | null>(null)
  const [provider, setProvider] = useState<'gemini' | 'groq'>('gemini')
  const [model, setModel] = useState('gemini-3.5-flash-lite')
  const [systemPrompt, setSystemPrompt] = useState(
    'Privilégie toujours la sécurité et le mode simulation par défaut.'
  )
  const [userPrompt, setUserPrompt] = useState(
    'Crée une automatisation qui simule le classement de mon dossier Téléchargements.'
  )
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [proposal, setProposal] = useState<AiWorkflowProposal | null>(null)
  const [savedMsg, setSavedMsg] = useState<string | null>(null)

  useEffect(() => {
    void fetchAiStatus()
      .then(setStatus)
      .catch((err) => {
        if (err instanceof Error && err.message === 'SESSION_EXPIRED') {
          onSessionExpired()
        }
      })
  }, [onSessionExpired])

  const handleProviderChange = (next: 'gemini' | 'groq') => {
    setProvider(next)
    setModel(next === 'gemini' ? 'gemini-3.5-flash-lite' : 'llama-3.3-70b-versatile')
  }

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    setError(null)
    setProposal(null)
    setSavedMsg(null)
    try {
      const res = await generateWorkflowWithAi({
        provider,
        model,
        systemPrompt,
        userPrompt,
      })
      setProposal(res)
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Erreur'
      if (msg === 'SESSION_EXPIRED') {
        onSessionExpired()
        return
      }
      setError(msg)
    } finally {
      setLoading(false)
    }
  }

  const handleConvertToAutomation = async () => {
    if (!proposal) return
    try {
      const res = await createAutomation({
        name: proposal.name,
        description: proposal.description,
        target: proposal.target || 'agent',
        action: proposal.action,
        payload: proposal.payload || { dry_run: true },
        cron_expr: proposal.cron_expr || null,
      })
      setSavedMsg(`Automatisation créée avec succès (${res.id}).`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erreur')
    }
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      {/* État des clés côté serveur */}
      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
              <Shield className="h-4 w-4 text-emerald-500" />
              Fournisseurs IA (Proxy Serveur Sécurisé)
            </h2>
            <p className="mt-1 text-xs text-[var(--text-secondary)]">
              Aucune clé API n’est jamais envoyée au navigateur. Les appels passent par le Hub Cloud.
            </p>
          </div>

          <div className="flex items-center gap-2 text-xs">
            <span
              className={`rounded-full px-2.5 py-1 font-mono-code text-[11px] ${
                status?.geminiConfigured
                  ? 'bg-emerald-500/10 text-emerald-500'
                  : 'bg-zinc-500/15 text-zinc-400'
              }`}
            >
              Gemini : {status?.geminiConfigured ? 'Configuré' : 'Clé absente'}
            </span>
            <span
              className={`rounded-full px-2.5 py-1 font-mono-code text-[11px] ${
                status?.groqConfigured
                  ? 'bg-emerald-500/10 text-emerald-500'
                  : 'bg-zinc-500/15 text-zinc-400'
              }`}
            >
              Groq : {status?.groqConfigured ? 'Configuré' : 'Clé absente'}
            </span>
          </div>
        </div>
      </div>

      {/* Formulaire de génération */}
      <form
        onSubmit={handleGenerate}
        className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 sm:p-6 space-y-4"
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-medium text-[var(--text-secondary)]">
              Fournisseur
            </label>
            <select
              value={provider}
              onChange={(e) => handleProviderChange(e.target.value as 'gemini' | 'groq')}
              className="mt-1.5 w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-xs text-[var(--text-primary)] outline-none focus:border-violet-500"
            >
              <option value="gemini">Google Gemini (AI Studio)</option>
              <option value="groq">Groq (Llama 3.3 rapide)</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-[var(--text-secondary)]">
              Modèle
            </label>
            <input
              type="text"
              value={model}
              onChange={(e) => setModel(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 font-mono-code text-xs text-[var(--text-primary)] outline-none focus:border-violet-500"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium text-[var(--text-secondary)]">
            Instructions système
          </label>
          <input
            type="text"
            value={systemPrompt}
            onChange={(e) => setSystemPrompt(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-xs text-[var(--text-primary)] outline-none focus:border-violet-500"
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-[var(--text-secondary)]">
            Demande de workflow
          </label>
          <textarea
            rows={3}
            required
            value={userPrompt}
            onChange={(e) => setUserPrompt(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-xs text-[var(--text-primary)] outline-none focus:border-violet-500"
          />
        </div>

        {error && (
          <div className="flex items-start gap-2 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-xs text-red-400">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg bg-gradient-to-r from-violet-600 to-blue-600 px-4 py-2 text-xs font-semibold text-white hover:opacity-90 disabled:opacity-50"
          >
            {loading ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Sparkles className="h-3.5 w-3.5" />
            )}
            Proposer un workflow
          </button>
        </div>
      </form>

      {/* Proposition générée */}
      {proposal && (
        <div className="rounded-xl border border-violet-500/30 bg-[var(--bg-surface)] p-5 sm:p-6 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                {proposal.name}
              </h3>
              <p className="mt-1 text-xs text-[var(--text-secondary)]">
                {proposal.description}
              </p>
              <span className="mt-1 inline-block font-mono-code text-[11px] text-violet-400">
                Action autorisée : {proposal.action}
              </span>
            </div>

            <button
              type="button"
              onClick={() => void handleConvertToAutomation()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-500"
            >
              <Plus className="h-3.5 w-3.5" />
              Transformer en automatisation
            </button>
          </div>

          {proposal.steps && proposal.steps.length > 0 && (
            <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
              {proposal.steps.map((step, idx) => (
                <div
                  key={`${step.type}-${idx}`}
                  className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3 text-xs"
                >
                  <div className="font-mono-code text-[10px] uppercase text-violet-400">
                    {step.type}
                  </div>
                  <div className="mt-1 font-semibold text-[var(--text-primary)]">
                    {step.label}
                  </div>
                  <div className="mt-0.5 text-[11px] text-[var(--text-secondary)]">
                    {step.detail}
                  </div>
                </div>
              ))}
            </div>
          )}

          {savedMsg && (
            <div className="flex items-center justify-between rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-500">
              <span className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4" />
                {savedMsg}
              </span>
              <button
                type="button"
                onClick={() => onNavigate('automations')}
                className="font-semibold underline"
              >
                Voir mes automatisations
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
