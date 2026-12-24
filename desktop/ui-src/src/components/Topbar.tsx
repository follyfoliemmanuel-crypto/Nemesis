import { BellRing, Menu, Moon, Sun, Wifi, WifiOff } from 'lucide-react'
import { UpdateBadge } from './UpdateBadge'
import { useApp } from '../lib/app-context'
import type { PageDefinition } from '../navigation/registry'

export function Topbar({ page, onMenu }: { page: PageDefinition; onMenu: () => void }) {
  const { boot, setTheme, openConfirmations } = useApp()
  const pending = boot.confirmations.length
  const online = boot.network.online
  const connectedMode = boot.services.cloud.available

  return (
    <header
      className="sticky top-0 z-30 flex items-center gap-3 px-4 md:px-6 h-[68px] shrink-0"
      style={{
        background: 'color-mix(in srgb, var(--bg-app) 86%, transparent)',
        backdropFilter: 'blur(14px)',
        borderBottom: '1px solid var(--border-subtle)',
      }}
    >
      <button
        type="button"
        className="btn btn-secondary btn-icon lg:hidden"
        title="Ouvrir le menu"
        aria-label="Ouvrir le menu"
        onClick={onMenu}
      >
        <Menu size={18} />
      </button>

      <div className="min-w-0 flex-1">
        <h1 className="text-[16px] md:text-[18px] font-bold leading-tight truncate" style={{ color: 'var(--text-primary)' }}>
          {page.label}
        </h1>
        <p className="hidden sm:block text-[11.5px] mt-0.5 truncate" style={{ color: 'var(--text-muted)' }}>
          {page.subtitle}
        </p>
      </div>

      <div className="flex items-center gap-1.5 md:gap-2 shrink-0">
        <span
          className="hidden md:inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold"
          style={{
            background: 'var(--bg-elevated)',
            border: '1px solid var(--border-subtle)',
            color: 'var(--text-secondary)',
          }}
          title={
            connectedMode
              ? 'Mode connecté actif : les services distants que vous avez autorisés peuvent être contactés.'
              : 'Mode local : aucun service distant contacté sans votre autorisation.'
          }
        >
          <span
            className="h-1.5 w-1.5 rounded-full"
            style={{ background: connectedMode ? 'var(--accent)' : 'var(--success)' }}
          />
          {connectedMode ? 'Local + connecté' : 'Local uniquement'}
        </span>

        <span
          className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold"
          style={{
            background: online ? 'var(--info-soft)' : 'var(--bg-elevated)',
            border: '1px solid var(--border-subtle)',
            color: online ? 'var(--info)' : 'var(--text-secondary)',
          }}
          title={online ? 'Connexion Internet détectée (aucune donnée envoyée sans autorisation).' : 'Aucune connexion Internet : le mode local reste complet.'}
        >
          {online ? <Wifi size={13} /> : <WifiOff size={13} />}
          <span className="hidden sm:inline">{online ? 'En ligne' : 'Hors ligne'}</span>
        </span>

        <UpdateBadge />

        <button
          type="button"
          className="relative btn btn-secondary btn-icon"
          title={pending > 0 ? `${pending} confirmation(s) en attente` : 'Aucune confirmation en attente'}
          aria-label="Confirmations en attente"
          onClick={openConfirmations}
        >
          <BellRing size={17} />
          {pending > 0 && (
            <span
              className="absolute -top-1 -right-1 flex h-[18px] min-w-[18px] items-center justify-center rounded-full px-1 text-[10px] font-bold"
              style={{ background: 'var(--gradient-brand)', color: '#fff', boxShadow: '0 2px 8px rgba(0,0,0,0.3)' }}
            >
              {pending > 9 ? '9+' : pending}
            </span>
          )}
        </button>

        <button
          type="button"
          className="btn btn-secondary btn-icon"
          title={boot.config.theme === 'dark' ? 'Thème clair' : 'Thème sombre'}
          aria-label="Changer de thème"
          onClick={() => void setTheme(boot.config.theme === 'dark' ? 'light' : 'dark')}
        >
          {boot.config.theme === 'dark' ? <Sun size={17} /> : <Moon size={17} />}
        </button>
      </div>
    </header>
  )
}
