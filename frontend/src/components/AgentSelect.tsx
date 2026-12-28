import React from 'react'
import type { AgentRecord } from '../types/nemesis'

interface AgentSelectProps {
  agents: AgentRecord[]
  value: string
  onChange: (agentId: string) => void
  label: string
}

/** Choix du PC qui doit agir. */
export const AgentSelect: React.FC<AgentSelectProps> = ({ agents, value, onChange, label }) => (
  <select
    aria-label={label}
    value={value}
    onChange={(e) => onChange(e.target.value)}
    className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs text-[var(--text-primary)] outline-none focus:border-violet-500"
  >
    <option value="">Choisir un PC…</option>
    {agents
      .filter((a) => !a.revoked_at)
      .map((a) => (
        <option key={a.agent_id} value={a.agent_id}>
          {a.name} {a.online ? '(en ligne)' : '(hors ligne)'}
        </option>
      ))}
  </select>
)
