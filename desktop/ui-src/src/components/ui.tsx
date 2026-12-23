import type { ButtonHTMLAttributes, CSSProperties, ReactNode } from 'react'
import { useEffect } from 'react'
import { AlertTriangle, Check, Info, Loader2, X } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { cn } from '../lib/cn'

export type Tone = 'success' | 'warning' | 'danger' | 'info' | 'neutral' | 'violet'

export function Card({
  children,
  className,
  padded = true,
  style,
}: {
  children: ReactNode
  className?: string
  padded?: boolean
  style?: CSSProperties
}) {
  return <div className={cn('card', padded && 'p-5', className)} style={style}>{children}</div>
}

export function CardTitle({
  title,
  subtitle,
  icon: Icon,
  action,
  className,
}: {
  title: ReactNode
  subtitle?: ReactNode
  icon?: LucideIcon
  action?: ReactNode
  className?: string
}) {
  return (
    <div className={cn('flex items-start justify-between gap-3 mb-4', className)}>
      <div className="flex items-start gap-3 min-w-0">
        {Icon && (
          <span
            className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl"
            style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}
          >
            <Icon size={18} />
          </span>
        )}
        <div className="min-w-0">
          <h3 className="text-[15px] font-semibold leading-tight" style={{ color: 'var(--text-primary)' }}>
            {title}
          </h3>
          {subtitle && (
            <p className="text-xs mt-1 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
              {subtitle}
            </p>
          )}
        </div>
      </div>
      {action && <div className="shrink-0 flex items-center gap-2">{action}</div>}
    </div>
  )
}

export function Badge({
  children,
  tone = 'neutral',
  icon: Icon,
  className,
}: {
  children: ReactNode
  tone?: Tone
  icon?: LucideIcon
  className?: string
}) {
  return (
    <span className={cn('badge', `badge-${tone}`, className)}>
      {Icon && <Icon size={12} />}
      {children}
    </span>
  )
}

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger'
  size?: 'md' | 'sm'
  icon?: LucideIcon
  loading?: boolean
}

export function Button({
  children,
  variant = 'secondary',
  size = 'md',
  icon: Icon,
  loading = false,
  className,
  disabled,
  ...rest
}: ButtonProps) {
  return (
    <button
      className={cn('btn', `btn-${variant}`, size === 'sm' && 'btn-sm', className)}
      disabled={disabled || loading}
      {...rest}
    >
      {loading ? <Loader2 size={15} className="animate-spin" /> : Icon ? <Icon size={15} /> : null}
      {children}
    </button>
  )
}

export function IconButton({
  title,
  onClick,
  icon: Icon,
  disabled,
  className,
}: {
  title: string
  onClick?: () => void
  icon: LucideIcon
  disabled?: boolean
  className?: string
}) {
  return (
    <button
      type="button"
      title={title}
      aria-label={title}
      onClick={onClick}
      disabled={disabled}
      className={cn('btn btn-ghost btn-icon', className)}
    >
      <Icon size={17} />
    </button>
  )
}

export function Toggle({
  checked,
  onChange,
  disabled = false,
  label,
}: {
  checked: boolean
  onChange: (value: boolean) => void
  disabled?: boolean
  label?: string
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className="relative inline-flex shrink-0 items-center rounded-full transition-colors"
      style={{
        width: 42,
        height: 24,
        background: checked ? 'var(--gradient-brand)' : 'var(--border-strong)',
        opacity: disabled ? 0.5 : 1,
        cursor: disabled ? 'not-allowed' : 'pointer',
        border: 'none',
        padding: 2,
      }}
    >
      <span
        className="block rounded-full bg-white shadow-sm transition-transform"
        style={{
          width: 20,
          height: 20,
          transform: checked ? 'translateX(18px)' : 'translateX(0)',
        }}
      />
    </button>
  )
}

export function SwitchRow({
  title,
  description,
  checked,
  onChange,
  disabled = false,
}: {
  title: ReactNode
  description?: ReactNode
  checked: boolean
  onChange: (value: boolean) => void
  disabled?: boolean
}) {
  return (
    <div className="flex items-center justify-between gap-4 py-3">
      <div className="min-w-0">
        <div className="text-[13.5px] font-medium" style={{ color: 'var(--text-primary)' }}>
          {title}
        </div>
        {description && (
          <div className="text-xs mt-0.5 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
            {description}
          </div>
        )}
      </div>
      <Toggle checked={checked} onChange={onChange} disabled={disabled} />
    </div>
  )
}

export function Field({
  label,
  hint,
  children,
  className,
}: {
  label: ReactNode
  hint?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <div className={className}>
      <label className="label">{label}</label>
      {children}
      {hint && <div className="hint mt-1.5">{hint}</div>}
    </div>
  )
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
}: {
  icon: LucideIcon
  title: string
  description?: string
  action?: ReactNode
}) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-10 px-4">
      <div
        className="flex h-12 w-12 items-center justify-center rounded-2xl mb-3"
        style={{ background: 'var(--bg-elevated)', color: 'var(--text-muted)' }}
      >
        <Icon size={22} />
      </div>
      <div className="text-sm font-semibold" style={{ color: 'var(--text-primary)' }}>
        {title}
      </div>
      {description && (
        <div className="text-xs mt-1 max-w-sm leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
          {description}
        </div>
      )}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function Alert({
  tone = 'info',
  title,
  children,
  icon,
}: {
  tone?: 'info' | 'warning' | 'danger' | 'success'
  title?: ReactNode
  children?: ReactNode
  icon?: LucideIcon
}) {
  const palette: Record<string, { bg: string; color: string; border: string; Icon: LucideIcon }> = {
    info: { bg: 'var(--info-soft)', color: 'var(--info)', border: 'color-mix(in srgb, var(--info) 26%, transparent)', Icon: Info },
    warning: { bg: 'var(--warning-soft)', color: 'var(--warning)', border: 'color-mix(in srgb, var(--warning) 28%, transparent)', Icon: AlertTriangle },
    danger: { bg: 'var(--danger-soft)', color: 'var(--danger)', border: 'color-mix(in srgb, var(--danger) 28%, transparent)', Icon: AlertTriangle },
    success: { bg: 'var(--success-soft)', color: 'var(--success)', border: 'color-mix(in srgb, var(--success) 26%, transparent)', Icon: Check },
  }
  const p = palette[tone]
  const Icon = icon || p.Icon
  return (
    <div
      className="flex items-start gap-3 rounded-xl px-3.5 py-3 text-xs leading-relaxed"
      style={{ background: p.bg, border: `1px solid ${p.border}`, color: 'var(--text-primary)' }}
    >
      <Icon size={16} className="shrink-0 mt-0.5" style={{ color: p.color }} />
      <div className="min-w-0">
        {title && (
          <div className="font-semibold mb-0.5" style={{ color: p.color }}>
            {title}
          </div>
        )}
        {children && <div style={{ color: 'var(--text-secondary)' }}>{children}</div>}
      </div>
    </div>
  )
}

export function Modal({
  title,
  subtitle,
  onClose,
  children,
  footer,
  size = 'md',
}: {
  title: ReactNode
  subtitle?: ReactNode
  onClose: () => void
  children: ReactNode
  footer?: ReactNode
  size?: 'sm' | 'md' | 'lg' | 'xl'
}) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const widths: Record<string, string> = {
    sm: 'max-w-md',
    md: 'max-w-2xl',
    lg: 'max-w-4xl',
    xl: 'max-w-5xl',
  }

  return (
    <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose() }}>
      <div className={cn('modal-panel', widths[size])} role="dialog" aria-modal="true">
        <div
          className="flex items-start justify-between gap-4 px-5 py-4 sticky top-0 z-10"
          style={{ background: 'var(--bg-surface)', borderBottom: '1px solid var(--border-subtle)' }}
        >
          <div className="min-w-0">
            <h2 className="text-base font-semibold" style={{ color: 'var(--text-primary)' }}>
              {title}
            </h2>
            {subtitle && (
              <p className="text-xs mt-1" style={{ color: 'var(--text-secondary)' }}>
                {subtitle}
              </p>
            )}
          </div>
          <IconButton title="Fermer" icon={X} onClick={onClose} />
        </div>
        <div className="px-5 py-4">{children}</div>
        {footer && (
          <div
            className="flex items-center justify-end gap-2 px-5 py-3.5 sticky bottom-0"
            style={{ background: 'var(--bg-surface)', borderTop: '1px solid var(--border-subtle)' }}
          >
            {footer}
          </div>
        )}
      </div>
    </div>
  )
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-8 text-xs" style={{ color: 'var(--text-secondary)' }}>
      <Loader2 size={16} className="animate-spin" />
      {label || 'Chargement…'}
    </div>
  )
}

export function CodeBlock({ children, className }: { children: ReactNode; className?: string }) {
  return <pre className={cn('code-block', className)}>{children}</pre>
}

export function Divider({ className }: { className?: string }) {
  return <div className={cn('my-4', className)} style={{ borderTop: '1px solid var(--border-subtle)' }} />
}

export function StatCard({
  label,
  value,
  hint,
  icon: Icon,
  tone = 'violet',
  onClick,
}: {
  label: string
  value: ReactNode
  hint?: ReactNode
  icon: LucideIcon
  tone?: Tone
  onClick?: () => void
}) {
  const colors: Record<Tone, string> = {
    success: 'var(--success)',
    warning: 'var(--warning)',
    danger: 'var(--danger)',
    info: 'var(--info)',
    neutral: 'var(--text-secondary)',
    violet: 'var(--accent)',
  }
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={!onClick}
      className="card p-4 text-left transition-transform hover:-translate-y-0.5 w-full"
      style={{ cursor: onClick ? 'pointer' : 'default' }}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="text-[11.5px] font-medium uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
            {label}
          </div>
          <div className="text-[26px] font-bold leading-tight mt-1.5" style={{ color: 'var(--text-primary)' }}>
            {value}
          </div>
          {hint && (
            <div className="text-[11.5px] mt-1" style={{ color: 'var(--text-secondary)' }}>
              {hint}
            </div>
          )}
        </div>
        <span
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl"
          style={{ background: 'var(--bg-elevated)', color: colors[tone] }}
        >
          <Icon size={18} />
        </span>
      </div>
    </button>
  )
}
