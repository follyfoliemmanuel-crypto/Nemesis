import React from 'react'
import { AlertCircle, Inbox, Loader2, WifiOff } from 'lucide-react'

export type PanelVariant = 'loading' | 'empty' | 'error' | 'offline'

interface StatePanelProps {
  variant: PanelVariant
  title: string
  description: string
  actionLabel?: string
  onAction?: () => void
}

export const StatePanel: React.FC<StatePanelProps> = ({
  variant,
  title,
  description,
  actionLabel,
  onAction,
}) => {
  const iconMap: Record<PanelVariant, React.ReactNode> = {
    loading: <Loader2 className="h-6 w-6 animate-spin text-violet-500" />,
    empty: <Inbox className="h-6 w-6 text-[var(--text-secondary)]" />,
    error: <AlertCircle className="h-6 w-6 text-red-500" />,
    offline: <WifiOff className="h-6 w-6 text-amber-500" />,
  }

  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[var(--border-subtle)] bg-[var(--bg-surface)] px-6 py-12 text-center">
      <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-[var(--bg-elevated)]">
        {iconMap[variant]}
      </div>
      <h3 className="text-sm font-semibold text-[var(--text-primary)]">{title}</h3>
      <p className="mt-1 max-w-md text-xs leading-relaxed text-[var(--text-secondary)]">
        {description}
      </p>
      {actionLabel && onAction && (
        <button
          type="button"
          onClick={onAction}
          className="mt-4 inline-flex items-center rounded-lg bg-gradient-to-r from-violet-600 to-blue-600 px-3.5 py-2 text-xs font-medium text-white shadow-xs transition-opacity hover:opacity-90"
        >
          {actionLabel}
        </button>
      )}
    </div>
  )
}
