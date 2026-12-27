import { BellRing, Moon, Settings, Sun, Wifi, WifiOff } from 'lucide-react'
import logo from '../assets/logo.png'
import { useApp } from '../lib/app-context'
import { SECTIONS, getSection } from '../navigation/registry'
import type { PageId } from '../types'

export function Header({ page }: { page: PageId }) {
  const { boot, navigate, openConfirmations, setTheme } = useApp()
  const current = getSection(page)
  const pending = boot.confirmations.length
  const online = boot.network.online
  const dark = boot.config.theme === 'dark'
  const main = SECTIONS.filter((section) => section.id !== 'settings')
  const update = boot.services.update.update_available

  return (
    <header className="app-header">
      <div className="app-header-row">
        <button type="button" className="app-brand" onClick={() => navigate('home')} aria-label="Accueil">
          <img src={logo} alt="" />
          <span>{boot.config.assistant_name}</span>
        </button>

        <nav className="app-nav" aria-label="Navigation principale">
          {main.map((section) => (
            <button
              key={section.id}
              type="button"
              className="app-nav-item"
              aria-current={section.id === current.id ? 'page' : undefined}
              onClick={() => navigate(section.pages[0].id)}
            >
              {section.label}
            </button>
          ))}
        </nav>

        <div className="app-header-actions">
          <span className="app-status" title={online ? 'Internet est disponible. Rien n’est envoyé sans ton accord.' : 'Hors ligne : le rangement et les automatisations continuent.'}>
            {online ? <Wifi size={14} /> : <WifiOff size={14} />}
            {online ? 'En ligne' : 'Hors ligne'}
          </span>
          <button
            type="button"
            className="btn btn-ghost btn-icon relative"
            title={pending > 0 ? `${pending} demande(s) à valider` : 'Aucune demande à valider'}
            aria-label={pending > 0 ? `${pending} demandes à valider` : 'Aucune demande à valider'}
            onClick={openConfirmations}
          >
            <BellRing size={18} />
            {pending > 0 && <span className="app-count">{pending > 9 ? '9+' : pending}</span>}
          </button>
          <button
            type="button"
            className="btn btn-ghost btn-icon"
            title={dark ? 'Thème clair' : 'Thème sombre'}
            aria-label={dark ? 'Passer au thème clair' : 'Passer au thème sombre'}
            onClick={() => void setTheme(dark ? 'light' : 'dark')}
          >
            {dark ? <Sun size={18} /> : <Moon size={18} />}
          </button>
          <button
            type="button"
            className="btn btn-ghost btn-icon relative"
            title={update ? 'Réglages — une mise à jour est disponible' : 'Réglages'}
            aria-label="Réglages"
            aria-current={current.id === 'settings' ? 'page' : undefined}
            onClick={() => navigate('settings')}
          >
            <Settings size={18} />
            {update && <span className="app-dot" />}
          </button>
        </div>
      </div>

      {current.pages.length > 1 && (
        <nav className="app-subnav" aria-label={current.label}>
          {current.pages.map((item) => (
            <button
              key={item.id}
              type="button"
              className="app-subnav-item"
              aria-current={item.id === page ? 'page' : undefined}
              onClick={() => navigate(item.id)}
            >
              {item.tab}
            </button>
          ))}
        </nav>
      )}
    </header>
  )
}
