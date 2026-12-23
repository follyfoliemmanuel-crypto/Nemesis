import { BellRing, CheckCircle2, Cloud, CloudOff, Moon, ShieldCheck, Sun, Wifi, WifiOff, X } from 'lucide-react'
import logo from '../assets/logo.png'
import { useApp } from '../lib/app-context'
import { NAV_GROUPS } from '../navigation/registry'
import type { PageId } from '../types'
import { cn } from '../lib/cn'

interface SidebarProps {
  page: PageId
  onNavigate: (page: PageId) => void
  mobileOpen: boolean
  onCloseMobile: () => void
}

export function Sidebar({ page, onNavigate, mobileOpen, onCloseMobile }: SidebarProps) {
  const { boot, setTheme, openConfirmations } = useApp()
  const pendingCount = boot.confirmations.length
  const online = boot.network.online
  const cloudEnabled = boot.services.cloud.available
  const assistantName = boot.config.assistant_name || 'NEMESIS'
  const watcherActive = boot.watcher.mode !== 'stopped'

  const content = (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-3 px-4 pt-5 pb-4">
        <div
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl overflow-hidden"
          style={{ background: 'var(--gradient-brand)', boxShadow: 'var(--shadow-glow)' }}
        >
          <img src={logo} alt="" className="h-9 w-9 object-contain" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="text-[15px] font-bold tracking-tight leading-tight" style={{ color: 'var(--text-primary)' }}>
            {assistantName}
          </div>
          <div className="text-[10.5px] uppercase tracking-[0.14em]" style={{ color: 'var(--text-muted)' }}>
            Desktop local-first
          </div>
        </div>
        <button
          type="button"
          className="btn btn-ghost btn-icon lg:hidden"
          title="Fermer le menu"
          aria-label="Fermer le menu"
          onClick={onCloseMobile}
        >
          <X size={18} />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 pb-3" aria-label="Navigation principale">
        {NAV_GROUPS.map((group) => (
          <div key={group.id}>
            <div className="nav-group-title">{group.label}</div>
            <div className="space-y-0.5">
              {group.pages.map((item) => {
                const Icon = item.icon
                const active = page === item.id
                const showBadge = item.showConfirmationBadge && pendingCount > 0
                return (
                  <button
                    key={item.id}
                    type="button"
                    className={cn('nav-item', active && 'nav-item-active')}
                    aria-current={active ? 'page' : undefined}
                    onClick={() => {
                      onNavigate(item.id)
                      onCloseMobile()
                    }}
                  >
                    <Icon size={17} className="shrink-0" />
                    <span className="flex-1 truncate">{item.label}</span>
                    {showBadge && (
                      <span
                        className="flex h-5 min-w-5 items-center justify-center rounded-full px-1.5 text-[10.5px] font-bold"
                        style={{ background: 'var(--warning-soft)', color: 'var(--warning)' }}
                        title={`${pendingCount} confirmation(s) en attente`}
                      >
                        {pendingCount}
                      </span>
                    )}
                  </button>
                )
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="px-3 pb-4 space-y-2.5">
        {pendingCount > 0 && (
          <button
            type="button"
            onClick={() => {
              openConfirmations()
              onCloseMobile()
            }}
            className="w-full flex items-center gap-2.5 rounded-xl px-3 py-2.5 text-left"
            style={{
              background: 'var(--warning-soft)',
              border: '1px solid color-mix(in srgb, var(--warning) 30%, transparent)',
              cursor: 'pointer',
            }}
          >
            <BellRing size={15} className="shrink-0" style={{ color: 'var(--warning)' }} />
            <span className="min-w-0 flex-1 text-[12px] font-semibold truncate" style={{ color: 'var(--text-primary)' }}>
              {pendingCount} action{pendingCount > 1 ? 's' : ''} à confirmer
            </span>
          </button>
        )}

        <div
          className="rounded-xl px-3 py-2.5"
          style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 text-[11.5px] font-semibold" style={{ color: 'var(--text-primary)' }}>
              <ShieldCheck size={13} style={{ color: 'var(--success)' }} />
              Mode local
            </span>
            <span className="text-[10px] font-semibold uppercase tracking-wide" style={{ color: 'var(--success)' }}>
              Toujours actif
            </span>
          </div>
          <div className="mt-2 space-y-1.5 text-[11px]" style={{ color: 'var(--text-secondary)' }}>
            <div className="flex items-center gap-1.5">
              {watcherActive ? (
                <CheckCircle2 size={12} style={{ color: 'var(--success)' }} />
              ) : (
                <span className="inline-block h-3 w-3 rounded-full" style={{ background: 'var(--text-muted)' }} />
              )}
              <span className="truncate">
                Surveillance {watcherActive ? `active · ${boot.watcher.mode}` : 'arrêtée'}
              </span>
            </div>
            <div className="flex items-center gap-1.5">
              {online ? <Wifi size={12} style={{ color: 'var(--info)' }} /> : <WifiOff size={12} style={{ color: 'var(--text-muted)' }} />}
              <span>{online ? 'Internet détecté' : 'Hors ligne'}</span>
            </div>
            <div className="flex items-center gap-1.5">
              {cloudEnabled ? (
                <Cloud size={12} style={{ color: 'var(--accent)' }} />
              ) : (
                <CloudOff size={12} style={{ color: 'var(--text-muted)' }} />
              )}
              <span>Connecté {cloudEnabled ? 'activé (facultatif)' : 'désactivé'}</span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            className="flex-1 flex items-center justify-center gap-1.5 rounded-lg py-2 text-[11.5px] font-medium"
            style={{
              background: 'var(--bg-elevated)',
              color: 'var(--text-secondary)',
              border: '1px solid var(--border-subtle)',
              cursor: 'pointer',
            }}
            onClick={() => onNavigate('dashboard')}
            title="Version de NEMESIS"
          >
            v{boot.app.version}
          </button>
          <button
            type="button"
            className="btn btn-secondary btn-icon"
            title={boot.config.theme === 'dark' ? 'Passer au thème clair' : 'Passer au thème sombre'}
            aria-label="Changer de thème"
            onClick={() => void setTheme(boot.config.theme === 'dark' ? 'light' : 'dark')}
          >
            {boot.config.theme === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
          </button>
        </div>
      </div>
    </div>
  )

  return (
    <>
      {/* Barre latérale fixe (grands écrans) */}
      <aside
        className="hidden lg:block shrink-0 h-full w-[254px]"
        style={{ background: 'var(--bg-sidebar)', borderRight: '1px solid var(--border-subtle)' }}
      >
        {content}
      </aside>

      {/* Tiroir mobile */}
      {mobileOpen && (
        <div className="fixed inset-0 z-[70] lg:hidden">
          <div
            className="absolute inset-0"
            style={{ background: 'rgba(2, 6, 18, 0.62)', backdropFilter: 'blur(4px)' }}
            onMouseDown={onCloseMobile}
          />
          <aside
            className="absolute left-0 top-0 h-full w-[276px] max-w-[85vw] shadow-2xl fade-in"
            style={{ background: 'var(--bg-sidebar)', borderRight: '1px solid var(--border-subtle)' }}
          >
            {content}
          </aside>
        </div>
      )}
    </>
  )
}
