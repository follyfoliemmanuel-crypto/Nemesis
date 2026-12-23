import React from 'react'
import type { ConnectionState } from '../types/nemesis'

interface StatusBadgeProps {
  label: string
  state: ConnectionState
  detail?: string
}

const STATE_STYLES: Record<
  ConnectionState,
  { dot: string; bg: string; text: string; stateText: string }
> = {
  online: {
    dot: 'bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.6)]',
    bg: 'bg-emerald-500/10 border-emerald-500/20',
    text: 'text-emerald-600 dark:text-emerald-400',
    stateText: 'En ligne',
  },
  offline: {
    dot: 'bg-zinc-400 dark:bg-zinc-500',
    bg: 'bg-zinc-500/10 border-zinc-500/20',
    text: 'text-zinc-600 dark:text-zinc-400',
    stateText: 'Hors ligne',
  },
  checking: {
    dot: 'bg-amber-500 animate-pulse',
    bg: 'bg-amber-500/10 border-amber-500/20',
    text: 'text-amber-600 dark:text-amber-400',
    stateText: 'Vérification...',
  },
}

export const StatusBadge: React.FC<StatusBadgeProps> = ({ label, state, detail }) => {
  const style = STATE_STYLES[state]

  return (
    <div
      className={`flex items-center justify-between gap-2 rounded-lg border px-2.5 py-1.5 text-xs transition-colors ${style.bg}`}
    >
      <div className="flex items-center gap-2 min-w-0">
        <span className={`h-2 w-2 shrink-0 rounded-full ${style.dot}`} />
        <span className="truncate font-medium text-[var(--text-primary)]">{label}</span>
      </div>
      <span className={`shrink-0 font-mono-code text-[11px] ${style.text}`}>
        {detail ?? style.stateText}
      </span>
    </div>
  )
}
