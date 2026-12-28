import React, { useState } from 'react'
import { Check, Download, Moon, RefreshCw, Server, Shield, Sun } from 'lucide-react'
import { exportCloudBackup, getAuthToken } from '../lib/api'
import type { SystemHealth, ThemeMode } from '../types/nemesis'
import { AgentsPanel } from '../components/AgentsPanel'
import { StatusBadge } from '../components/StatusBadge'

interface SettingsViewProps {
  theme: ThemeMode
  onSetTheme: (mode: ThemeMode) => void
  health: SystemHealth
  onUpdateHubUrl: (url: string) => void
  onTestConnection: () => void
}

export const SettingsView: React.FC<SettingsViewProps> = ({
  theme,
  onSetTheme,
  health,
  onUpdateHubUrl,
  onTestConnection,
}) => {
  const [urlInput, setUrlInput] = useState(health.hubUrl)
  const [savedFeedback, setSavedFeedback] = useState(false)
  const [backupMsg, setBackupMsg] = useState<string | null>(null)

  const handleDownloadBackup = async () => {
    setBackupMsg(null)
    try {
      const data = await exportCloudBackup()
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `nemesis-backup-${new Date().toISOString().slice(0, 10)}.json`
      a.click()
      URL.revokeObjectURL(url)
      setBackupMsg('Sauvegarde JSON téléchargée.')
    } catch (err) {
      setBackupMsg(err instanceof Error ? err.message : 'Erreur sauvegarde')
    }
  }

  const handleSaveUrl = (e: React.FormEvent) => {
    e.preventDefault()
    const cleaned = urlInput.trim().replace(/\/+$/, '')
    if (!cleaned) return
    onUpdateHubUrl(cleaned)
    setSavedFeedback(true)
    setTimeout(() => setSavedFeedback(false), 2000)
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      {/* Apparence */}
      <section className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 sm:p-6">
        <h2 className="text-sm font-semibold text-[var(--text-primary)]">Apparence</h2>
        <p className="mt-1 text-xs text-[var(--text-secondary)]">
          Choisis le thème de l’interface. Le réglage est mémorisé localement sur cet appareil.
        </p>

        <div className="mt-4 grid grid-cols-2 gap-3 max-w-md">
          <button
            type="button"
            onClick={() => onSetTheme('dark')}
            className={`flex items-center gap-3 rounded-xl border p-3.5 text-left transition-all ${
              theme === 'dark'
                ? 'border-violet-500 bg-violet-500/10 text-[var(--text-primary)]'
                : 'border-[var(--border-subtle)] bg-[var(--bg-elevated)]/50 text-[var(--text-secondary)] hover:border-[var(--border-strong)]'
            }`}
          >
            <Moon className="h-4 w-4 text-violet-400" />
            <div>
              <div className="text-xs font-semibold">Thème sombre</div>
              <div className="text-[11px] opacity-75">Par défaut</div>
            </div>
          </button>

          <button
            type="button"
            onClick={() => onSetTheme('light')}
            className={`flex items-center gap-3 rounded-xl border p-3.5 text-left transition-all ${
              theme === 'light'
                ? 'border-violet-500 bg-violet-500/10 text-[var(--text-primary)]'
                : 'border-[var(--border-subtle)] bg-[var(--bg-elevated)]/50 text-[var(--text-secondary)] hover:border-[var(--border-strong)]'
            }`}
          >
            <Sun className="h-4 w-4 text-amber-500" />
            <div>
              <div className="text-xs font-semibold">Thème clair</div>
              <div className="text-[11px] opacity-75">Haute luminosité</div>
            </div>
          </button>
        </div>
      </section>

      {/* Connexion Hub Cloud */}
      <section className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 sm:p-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
              <Server className="h-4 w-4 text-violet-500" />
              Connexion au Hub Cloud (Cloudflare Worker)
            </h2>
            <p className="mt-1 text-xs text-[var(--text-secondary)]">
              Adresse de l’API centrale (locale via Wrangler ou déployée sur Cloudflare).
            </p>
          </div>
          <button
            type="button"
            onClick={onTestConnection}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] transition-colors hover:border-[var(--border-strong)]"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${health.cloud === 'checking' ? 'animate-spin' : ''}`}
            />
            Tester
          </button>
        </div>

        <form onSubmit={handleSaveUrl} className="mt-4 flex flex-col gap-2 sm:flex-row">
          <input
            type="url"
            value={urlInput}
            onChange={(e) => setUrlInput(e.target.value)}
            placeholder="http://localhost:8787"
            className="flex-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 font-mono-code text-xs text-[var(--text-primary)] outline-none focus:border-violet-500"
          />
          <button
            type="submit"
            className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-gradient-to-r from-violet-600 to-blue-600 px-4 py-2 text-xs font-medium text-white transition-opacity hover:opacity-90"
          >
            {savedFeedback ? (
              <>
                <Check className="h-3.5 w-3.5" />
                Enregistré
              </>
            ) : (
              'Enregistrer'
            )}
          </button>
        </form>

        <div className="mt-4 grid gap-2.5 sm:grid-cols-2">
          <StatusBadge
            label="Hub Cloud"
            state={health.cloud}
            detail={
              health.cloud === 'online' && health.cloudLatencyMs !== null
                ? `${health.cloudLatencyMs} ms`
                : undefined
            }
          />
          <StatusBadge label="Agent Windows" state={health.agent} />
        </div>

        {health.lastCheckedAt && (
          <p className="mt-2.5 font-mono-code text-[11px] text-[var(--text-secondary)]">
            Dernière vérification : {health.lastCheckedAt}
          </p>
        )}
      </section>

      {getAuthToken() && <AgentsPanel />}

      {/* Sécurité & Sauvegardes */}
      <section className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 sm:p-6">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
          <Shield className="h-4 w-4 text-emerald-500" />
          Sécurité & Sauvegardes
        </h2>
        <p className="mt-1 text-xs leading-relaxed text-[var(--text-secondary)]">
          Aucune clé API (Gemini, Groq, Activepieces ou token d’agent) n’est stockée dans le
          navigateur. Tu peux exporter une sauvegarde JSON complète de tes automatisations et
          journaux D1 à tout moment.
        </p>

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={!getAuthToken()}
            onClick={() => void handleDownloadBackup()}
            className="inline-flex items-center gap-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3.5 py-2 text-xs font-medium text-[var(--text-primary)] transition-colors hover:border-violet-500/50 disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5 text-violet-500" />
            Exporter sauvegarde JSON (D1)
          </button>
          {!getAuthToken() && (
            <span className="text-[11px] text-[var(--text-secondary)]">
              Connecte-toi d’abord pour exporter les données du Hub.
            </span>
          )}
        </div>
        {backupMsg && (
          <p className="mt-2 font-mono-code text-[11px] text-emerald-500">{backupMsg}</p>
        )}
      </section>
    </div>
  )
}
