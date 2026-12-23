import React from 'react'
import { LogOut, Menu, Moon, Sun } from 'lucide-react'
import type { AuthUser, NavTab, ThemeMode } from '../types/nemesis'
import { NAV_ITEMS } from './Sidebar'

interface TopBarProps {
  activeTab: NavTab
  theme: ThemeMode
  user: AuthUser | null
  onToggleTheme: () => void
  onOpenMobileMenu: () => void
  onLogout: () => void
}

export const TopBar: React.FC<TopBarProps> = ({
  activeTab,
  theme,
  user,
  onToggleTheme,
  onOpenMobileMenu,
  onLogout,
}) => {
  const current = NAV_ITEMS.find((item) => item.id === activeTab)

  return (
    <header className="flex h-14 shrink-0 items-center justify-between border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]/80 px-4 backdrop-blur-md sm:px-6">
      <div className="flex items-center gap-3 min-w-0">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          className="rounded-lg p-1.5 text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)] lg:hidden"
          aria-label="Ouvrir le menu"
        >
          <Menu className="h-5 w-5" />
        </button>

        <div className="min-w-0">
          <h1 className="truncate text-base font-semibold tracking-tight text-[var(--text-primary)]">
            {current?.label}
          </h1>
          <p className="hidden truncate text-xs text-[var(--text-secondary)] sm:block">
            {current?.description}
          </p>
        </div>
      </div>

      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={onToggleTheme}
          className="inline-flex items-center gap-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] transition-colors hover:border-[var(--border-strong)]"
          title={theme === 'dark' ? 'Passer au thème clair' : 'Passer au thème sombre'}
        >
          {theme === 'dark' ? (
            <>
              <Sun className="h-3.5 w-3.5 text-amber-400" />
              <span className="hidden sm:inline">Clair</span>
            </>
          ) : (
            <>
              <Moon className="h-3.5 w-3.5 text-violet-600" />
              <span className="hidden sm:inline">Sombre</span>
            </>
          )}
        </button>

        {user && (
          <button
            type="button"
            onClick={onLogout}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs font-medium text-[var(--text-secondary)] transition-colors hover:border-red-500/40 hover:text-red-500"
            title={`Déconnecter ${user.email}`}
          >
            <LogOut className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Déconnexion</span>
          </button>
        )}
      </div>
    </header>
  )
}
