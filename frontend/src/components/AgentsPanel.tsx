import React, { useCallback, useEffect, useState } from 'react'
import { Monitor, Plus, RefreshCw } from 'lucide-react'
import { createAgent, fetchAgents, renewAgentKeys, revokeAgent } from '../lib/api'
import type { AgentKeys, AgentRecord } from '../types/nemesis'

const button =
  'inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:border-violet-500/50 disabled:opacity-50'

type Pending = { id: string; action: 'keys' | 'revoke' }

export const AgentsPanel: React.FC = () => {
  const [agents, setAgents] = useState<AgentRecord[] | null>(null)
  const [name, setName] = useState('')
  const [keys, setKeys] = useState<AgentKeys | null>(null)
  const [confirm, setConfirm] = useState<Pending | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const run = useCallback(async (work?: () => Promise<AgentKeys | void>) => {
    setBusy(true)
    setError(null)
    try {
      if (work) setKeys((await work()) || null)
      setAgents(await fetchAgents())
      return true
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Erreur'
      setError(
        msg === 'SESSION_EXPIRED'
          ? 'Ta session est terminée : reconnecte-toi.'
          : msg === 'Failed to fetch'
            ? 'Le hub ne répond pas.'
            : msg
      )
      return false
    } finally {
      setBusy(false)
      setConfirm(null)
    }
  }, [])

  useEffect(() => {
    void run()
  }, [run])

  return (
    <section className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 sm:p-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
            <Monitor className="h-4 w-4 text-violet-500" />
            Mes PC
          </h2>
          <p className="mt-1 text-xs text-[var(--text-secondary)]">
            Chaque PC a son identifiant et ses propres clés. En retirer un ne change rien pour les autres.
          </p>
        </div>
        <button type="button" className={button} disabled={busy} onClick={() => void run()}>
          <RefreshCw className="h-3.5 w-3.5" />
          Actualiser
        </button>
      </div>

      <form
        className="mt-4 flex flex-col gap-2 sm:flex-row"
        onSubmit={(e) => {
          e.preventDefault()
          void run(() => createAgent(name.trim())).then((ok) => ok && setName(''))
        }}
      >
        <input
          aria-label="Nom du nouveau PC"
          value={name}
          maxLength={60}
          onChange={(e) => setName(e.target.value)}
          placeholder="Nom du PC, par exemple : PC du bureau"
          className="flex-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-xs text-[var(--text-primary)] outline-none focus:border-violet-500"
        />
        <button type="submit" className={button} disabled={busy || !name.trim()}>
          <Plus className="h-3.5 w-3.5" />
          Ajouter ce PC
        </button>
      </form>

      {error && <p role="alert" className="mt-3 text-xs text-red-500">{error}</p>}

      {keys && (
        <div className="mt-4 rounded-lg border border-amber-500/40 bg-amber-500/10 p-4 text-xs text-[var(--text-primary)]">
          <p className="font-semibold">Recopie ces trois valeurs maintenant : elles ne seront plus affichées.</p>
          <p className="mt-1 text-[var(--text-secondary)]">
            Sur le PC : NEMESIS → espace admin → Connexions.
          </p>
          <dl className="mt-3 space-y-2">
            {[
              ['Identifiant de ce PC', keys.agent_id],
              ['Jeton du hub', keys.token],
              ['Secret de signature', keys.hmac_secret],
            ].map(([label, value]) => (
              <div key={label}>
                <dt className="text-[var(--text-secondary)]">{label}</dt>
                <dd className="select-all break-all font-mono-code">{value}</dd>
              </div>
            ))}
          </dl>
          <button type="button" className={`${button} mt-3`} onClick={() => setKeys(null)}>
            C’est noté
          </button>
        </div>
      )}

      {agents?.length === 0 && (
        <p className="mt-4 text-xs text-[var(--text-secondary)]">Aucun PC pour l’instant.</p>
      )}
      <ul className="mt-4 space-y-2">
        {agents?.map((a) => (
          <li
            key={a.agent_id}
            className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--border-subtle)] p-3"
          >
            <div className="min-w-0 text-xs">
              <div className="font-semibold text-[var(--text-primary)]">{a.name}</div>
              <div className="font-mono-code text-[11px] text-[var(--text-secondary)]">{a.agent_id}</div>
              <div className="mt-1 text-[var(--text-secondary)]">
                <span className={a.online ? 'text-emerald-500' : ''}>
                  {a.revoked_at ? 'Retiré' : a.online ? 'En ligne' : 'Hors ligne'}
                </span>
                {' · '}
                {a.last_seen_at
                  ? `vu le ${new Date(a.last_seen_at).toLocaleString('fr-FR')}`
                  : 'jamais connecté'}
                {a.pending_tasks > 0 && ` · ${a.pending_tasks} tâche(s) en attente`}
                {!a.own_keys && ' · utilise encore le jeton commun'}
              </div>
            </div>
            {confirm?.id === a.agent_id ? (
              <div className="flex flex-wrap items-center gap-2 text-xs text-[var(--text-secondary)]">
                {confirm.action === 'keys' ? 'Ses clés actuelles ne marcheront plus.' : 'Ce PC ne recevra plus rien.'}
                <button
                  type="button"
                  className={button}
                  disabled={busy}
                  onClick={() =>
                    void run(() => (confirm.action === 'keys' ? renewAgentKeys(a.agent_id) : revokeAgent(a.agent_id)))
                  }
                >
                  Confirmer
                </button>
                <button type="button" className={button} onClick={() => setConfirm(null)}>
                  Annuler
                </button>
              </div>
            ) : (
              <div className="flex gap-2">
                <button type="button" className={button} onClick={() => setConfirm({ id: a.agent_id, action: 'keys' })}>
                  Nouvelles clés
                </button>
                {!a.revoked_at && (
                  <button type="button" className={button} onClick={() => setConfirm({ id: a.agent_id, action: 'revoke' })}>
                    Retirer
                  </button>
                )}
              </div>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}
