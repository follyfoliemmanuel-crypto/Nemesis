import { useCallback, useEffect, useRef, useState } from 'react'
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from 'lucide-react'
import type { ToastType } from '../lib/app-context'
import type { OzToast } from '../types'

const TOAST_STYLES: Record<ToastType, { color: string; border: string; Icon: typeof Info }> = {
  success: { color: 'var(--success)', border: 'color-mix(in srgb, var(--success) 30%, transparent)', Icon: CheckCircle2 },
  error: { color: 'var(--danger)', border: 'color-mix(in srgb, var(--danger) 32%, transparent)', Icon: XCircle },
  warning: { color: 'var(--warning)', border: 'color-mix(in srgb, var(--warning) 32%, transparent)', Icon: AlertTriangle },
  info: { color: 'var(--info)', border: 'color-mix(in srgb, var(--info) 30%, transparent)', Icon: Info },
}

export function ToastStack({ toasts, onDismiss }: { toasts: OzToast[]; onDismiss: (id: number) => void }) {
  return (
    <div className="toast-stack" aria-live="polite">
      {toasts.map((toast) => {
        const style = TOAST_STYLES[toast.type] || TOAST_STYLES.info
        const Icon = style.Icon
        return (
          <div
            key={toast.id}
            className="toast items-start"
            role={toast.type === 'error' ? 'alert' : 'status'}
            style={{ borderColor: style.border }}
          >
            <Icon size={17} className="shrink-0 mt-0.5" style={{ color: style.color }} />
            <div className="flex-1 min-w-0 text-[12.5px] leading-snug" style={{ color: 'var(--text-primary)' }}>
              {toast.message}
            </div>
            <button
              type="button"
              onClick={() => onDismiss(toast.id)}
              title="Fermer"
              aria-label="Fermer la notification"
              style={{ background: 'none', border: 'none', color: 'var(--text-muted)', cursor: 'pointer', display: 'inline-flex', padding: 2 }}
            >
              <X size={14} />
            </button>
          </div>
        )
      })}
    </div>
  )
}

export function useToasts() {
  const [toasts, setToasts] = useState<OzToast[]>([])
  const nextId = useRef(0)
  const timers = useRef<number[]>([])

  const dismiss = useCallback((id: number) => setToasts((prev) => prev.filter((t) => t.id !== id)), [])

  const notify = useCallback((type: ToastType, message: string) => {
    if (!message) return
    const id = ++nextId.current
    setToasts((prev) => [...prev.slice(-3), { id, type, message }])
    const ttl = type === 'error' ? 8000 : type === 'warning' ? 6500 : 4500
    timers.current.push(window.setTimeout(() => setToasts((prev) => prev.filter((t) => t.id !== id)), ttl))
  }, [])

  useEffect(
    () => () => {
      timers.current.forEach((timer) => window.clearTimeout(timer))
      timers.current = []
    },
    []
  )

  return { toasts, notify, dismiss }
}
