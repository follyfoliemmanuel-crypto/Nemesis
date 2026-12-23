import React from 'react'
import {
  LayoutDashboard,
  Bot,
  GitBranch,
  Activity,
  Sparkles,
  Settings,
  PanelLeftClose,
  PanelLeftOpen,
  X,
  RefreshCw,
} from 'lucide-react'
import type { NavItemConfig, NavTab, SystemHealth } from '../types/nemesis'
import { StatusBadge } from './StatusBadge'

export const NAV_ITEMS: NavItemConfig[] = [
  {
    id: 'dashboard',
    label: 'Tableau de bord',
    description: 'Vue d’ensemble et état du système',
    stageLabel: 'Étape 3',
  },
  {
    id: 'automations',
    label: 'Mes automatisations',
    description: 'Robots actifs, en pause et historique',
    stageLabel: 'Étape 7',
  },
  {
    id: 'workflows',
    label: 'Créateur de workflows',
    description: 'Éditeur visuel Déclencheur → Action',
    stageLabel: 'Étape 7',
  },
  {
    id: 'activity',
    label: 'Centre d’activités',
    description: 'Journaux, fichiers traités et annulation',
    stageLabel: 'Étape 3',
  },
  {
    id: 'ai',
    label: 'Intelligence artificielle',
    description: 'Assistant Gemini / Groq et génération',
    stageLabel: 'Étape 7',
  },
  {
    id: 'settings',
    label: 'Paramètres',
    description: 'Apparence, Hub Cloud, Agent & Sécurité',
  },
]

const ICONS: Record<NavTab, React.ComponentType<{ className?: string }>> = {
  dashboard: LayoutDashboard,
  automations: Bot,
  workflows: GitBranch,
  activity: Activity,
  ai: Sparkles,
  settings: Settings,
}

interface SidebarProps {
  activeTab: NavTab
  onSelectTab: (tab: NavTab) => void
  collapsed: boolean
  onToggleCollapse: () => void
  mobileOpen: boolean
  onCloseMobile: () => void
  health: SystemHealth
  onRefreshHealth: () => void
}

export const Sidebar: React.FC<SidebarProps> = ({
  activeTab,
  onSelectTab,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  health,
  onRefreshHealth,
}) => {
  const handleSelect = (tab: NavTab) => {
    onSelectTab(tab)
    onCloseMobile()
  }

  return (
    <>
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/60 backdrop-blur-xs lg:hidden"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-50 flex flex-col border-r border-[var(--border-subtle)] bg-[var(--bg-surface)] transition-all duration-200 lg:static ${
          mobileOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        } ${collapsed ? 'w-[72px]' : 'w-64'}`}
      >
        {/* En-tête marque */}
        <div className="flex h-14 items-center justify-between border-b border-[var(--border-subtle)] px-3.5">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-violet-600 to-blue-500 text-sm font-bold text-white shadow-sm">
              N
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <span className="block truncate text-sm font-semibold tracking-tight text-[var(--text-primary)]">
                  NEMESIS
                </span>
                <span className="block truncate font-mono-code text-[10px] text-[var(--text-secondary)]">
                  v0.2 • CORE UI
                </span>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={onToggleCollapse}
            className="hidden rounded-md p-1.5 text-[var(--text-secondary)] transition-colors hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)] lg:inline-flex"
            title={collapsed ? 'Déplier le menu' : 'Réduire le menu'}
            aria-label={collapsed ? 'Déplier le menu' : 'Réduire le menu'}
          >
            {collapsed ? (
              <PanelLeftOpen className="h-4 w-4" />
            ) : (
              <PanelLeftClose className="h-4 w-4" />
            )}
          </button>

          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded-md p-1.5 text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] lg:hidden"
            aria-label="Fermer le menu"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Indicateurs de santé en direct */}
        {!collapsed && (
          <div className="border-b border-[var(--border-subtle)] p-3 space-y-1.5">
            <div className="flex items-center justify-between px-0.5">
              <span className="text-[11px] font-medium uppercase tracking-wider text-[var(--text-secondary)]">
                État système
              </span>
              <button
                type="button"
                onClick={onRefreshHealth}
                className="rounded p-1 text-[var(--text-secondary)] transition-colors hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
                title="Tester la connexion au Hub"
                aria-label="Tester la connexion au Hub"
              >
                <RefreshCw
                  className={`h-3 w-3 ${health.cloud === 'checking' ? 'animate-spin' : ''}`}
                />
              </button>
            </div>
            <StatusBadge
              label="Hub Cloud"
              state={health.cloud}
              detail={
                health.cloud === 'online' && health.cloudLatencyMs !== null
                  ? `${health.cloudLatencyMs} ms`
                  : undefined
              }
            />
            <StatusBadge label="Agent PC" state={health.agent} />
          </div>
        )}

        {/* Navigation principale */}
        <nav className="flex-1 space-y-1 overflow-y-auto p-2.5">
          {NAV_ITEMS.map((item) => {
            const Icon = ICONS[item.id]
            const isActive = activeTab === item.id

            return (
              <button
                key={item.id}
                type="button"
                onClick={() => handleSelect(item.id)}
                title={collapsed ? item.label : undefined}
                className={`group flex w-full items-center gap-3 rounded-lg px-2.5 py-2 text-left text-sm font-medium transition-all ${
                  isActive
                    ? 'bg-gradient-to-r from-violet-600/15 to-blue-500/10 text-violet-600 dark:text-violet-300 border border-violet-500/25'
                    : 'text-[var(--text-secondary)] border border-transparent hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]'
                }`}
              >
                <Icon
                  className={`h-4 w-4 shrink-0 ${
                    isActive
                      ? 'text-violet-600 dark:text-violet-400'
                      : 'text-[var(--text-secondary)] group-hover:text-[var(--text-primary)]'
                  }`}
                />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </button>
            )
          })}
        </nav>

        {/* Pied de barre latérale */}
        {!collapsed && (
          <div className="border-t border-[var(--border-subtle)] p-3">
            <div className="rounded-lg bg-[var(--bg-elevated)] px-3 py-2 text-xs">
              <p className="font-medium text-[var(--text-primary)]">Architecture Hybride</p>
              <p className="mt-0.5 text-[11px] text-[var(--text-secondary)]">
                Cloudflare Hub + Agent Python
              </p>
            </div>
          </div>
        )}
      </aside>
    </>
  )
}
