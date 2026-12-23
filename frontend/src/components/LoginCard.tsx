import React, { useState } from 'react'
import { AlertCircle, Loader2, Lock } from 'lucide-react'
import { login } from '../lib/api'
import type { AuthUser } from '../types/nemesis'

interface LoginCardProps {
  hubUrl: string
  onLoggedIn: (user: AuthUser) => void
  onOpenSettings: () => void
}

export const LoginCard: React.FC<LoginCardProps> = ({
  hubUrl,
  onLoggedIn,
  onOpenSettings,
}) => {
  const [email, setEmail] = useState('admin@nemesis.local')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setLoading(true)
    try {
      const user = await login(email, password)
      onLoggedIn(user)
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Erreur de connexion'
      setError(
        msg === 'SESSION_EXPIRED'
          ? 'Email ou mot de passe incorrect.'
          : msg === 'Failed to fetch'
            ? `Impossible de joindre le Hub (${hubUrl}). Vérifie qu’il est démarré.`
            : msg
      )
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="mx-auto mt-8 max-w-md rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-sm">
      <div className="flex items-center gap-3">
        <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-gradient-to-br from-violet-600 to-blue-600 text-white">
          <Lock className="h-5 w-5" />
        </div>
        <div>
          <h2 className="text-base font-semibold text-[var(--text-primary)]">
            Connexion à NEMESIS
          </h2>
          <p className="text-xs text-[var(--text-secondary)]">
            Authentification sécurisée vers <span className="font-mono-code">{hubUrl}</span>
          </p>
        </div>
      </div>

      {error && (
        <div className="mt-4 flex items-start gap-2 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-xs text-red-500 dark:text-red-400">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} className="mt-5 space-y-4">
        <div>
          <label className="block text-xs font-medium text-[var(--text-secondary)]">
            Email
          </label>
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-xs text-[var(--text-primary)] outline-none focus:border-violet-500"
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-[var(--text-secondary)]">
            Mot de passe
          </label>
          <input
            type="password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="••••••••"
            className="mt-1.5 w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-xs text-[var(--text-primary)] outline-none focus:border-violet-500"
          />
        </div>

        <button
          type="submit"
          disabled={loading}
          className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-gradient-to-r from-violet-600 to-blue-600 px-4 py-2.5 text-xs font-semibold text-white transition-opacity hover:opacity-90 disabled:opacity-50"
        >
          {loading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
          Se connecter
        </button>
      </form>

      <div className="mt-4 flex items-center justify-between border-t border-[var(--border-subtle)] pt-3 text-[11px] text-[var(--text-secondary)]">
        <span>Mot de passe local dans cloud-hub/.dev.vars</span>
        <button
          type="button"
          onClick={onOpenSettings}
          className="font-medium text-violet-500 hover:underline"
        >
          Paramètres
        </button>
      </div>
    </div>
  )
}
