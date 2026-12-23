import { useCallback, useEffect, useState } from 'react'
import type { AuthUser, NavTab, SystemHealth, ThemeMode } from './types/nemesis'
import {
  clearAuthSession,
  DEFAULT_HUB_URL,
  getStoredUser,
  HUB_URL_STORAGE_KEY,
} from './lib/api'
import { Sidebar } from './components/Sidebar'
import { TopBar } from './components/TopBar'
import { LoginCard } from './components/LoginCard'
import { DashboardView } from './pages/DashboardView'
import { ActivityView } from './pages/ActivityView'
import { AutomationsView } from './pages/AutomationsView'
import { WorkflowBuilderView } from './pages/WorkflowBuilderView'
import { AiAssistantView } from './pages/AiAssistantView'
import { SettingsView } from './pages/SettingsView'

const THEME_STORAGE_KEY = 'nemesis_theme'

export function App() {
  const [theme, setTheme] = useState<ThemeMode>(() => {
    const saved = localStorage.getItem(THEME_STORAGE_KEY)
    return saved === 'light' ? 'light' : 'dark'
  })

  const [user, setUser] = useState<AuthUser | null>(() => getStoredUser())
  const [activeTab, setActiveTab] = useState<NavTab>('dashboard')
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  const [health, setHealth] = useState<SystemHealth>(() => ({
    cloud: 'offline',
    agent: 'offline',
    cloudLatencyMs: null,
    lastCheckedAt: null,
    hubUrl: localStorage.getItem(HUB_URL_STORAGE_KEY) || DEFAULT_HUB_URL,
  }))

  useEffect(() => {
    const root = document.documentElement
    if (theme === 'dark') {
      root.classList.add('dark')
    } else {
      root.classList.remove('dark')
    }
    localStorage.setItem(THEME_STORAGE_KEY, theme)
  }, [theme])

  const checkHubHealth = useCallback(async (targetUrl?: string) => {
    const hubUrl = targetUrl || localStorage.getItem(HUB_URL_STORAGE_KEY) || DEFAULT_HUB_URL
    setHealth((prev) => ({ ...prev, cloud: 'checking', hubUrl }))

    const started = performance.now()
    try {
      const controller = new AbortController()
      const timeout = setTimeout(() => controller.abort(), 3000)
      const res = await fetch(`${hubUrl}/api/health`, { signal: controller.signal })
      clearTimeout(timeout)

      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = (await res.json()) as { agentOnline?: boolean }
      const latency = Math.round(performance.now() - started)

      setHealth({
        cloud: 'online',
        agent: data.agentOnline ? 'online' : 'offline',
        cloudLatencyMs: latency,
        lastCheckedAt: new Date().toLocaleTimeString('fr-FR'),
        hubUrl,
      })
    } catch {
      setHealth({
        cloud: 'offline',
        agent: 'offline',
        cloudLatencyMs: null,
        lastCheckedAt: new Date().toLocaleTimeString('fr-FR'),
        hubUrl,
      })
    }
  }, [])

  useEffect(() => {
    void checkHubHealth()
  }, [checkHubHealth])

  const handleUpdateHubUrl = (url: string) => {
    localStorage.setItem(HUB_URL_STORAGE_KEY, url)
    void checkHubHealth(url)
  }

  const handleLogout = () => {
    clearAuthSession()
    setUser(null)
  }

  const renderContent = () => {
    if (activeTab === 'settings') {
      return (
        <SettingsView
          theme={theme}
          onSetTheme={setTheme}
          health={health}
          onUpdateHubUrl={handleUpdateHubUrl}
          onTestConnection={() => void checkHubHealth()}
        />
      )
    }

    if (!user) {
      return (
        <LoginCard
          hubUrl={health.hubUrl}
          onLoggedIn={(loggedUser) => {
            setUser(loggedUser)
            void checkHubHealth()
          }}
          onOpenSettings={() => setActiveTab('settings')}
        />
      )
    }

    switch (activeTab) {
      case 'dashboard':
        return (
          <DashboardView
            onSessionExpired={handleLogout}
            onNavigate={setActiveTab}
          />
        )
      case 'activity':
        return <ActivityView onSessionExpired={handleLogout} />
      case 'automations':
        return (
          <AutomationsView
            onSessionExpired={handleLogout}
            onNavigate={setActiveTab}
          />
        )
      case 'workflows':
        return (
          <WorkflowBuilderView
            onSessionExpired={handleLogout}
            onNavigate={setActiveTab}
          />
        )
      case 'ai':
        return (
          <AiAssistantView
            onSessionExpired={handleLogout}
            onNavigate={setActiveTab}
          />
        )
    }
  }

  return (
    <div className="flex h-screen overflow-hidden bg-[var(--bg-app)] text-[var(--text-primary)]">
      <Sidebar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
        health={health}
        onRefreshHealth={() => void checkHubHealth()}
      />

      <div className="flex flex-1 flex-col min-w-0 overflow-hidden">
        <TopBar
          activeTab={activeTab}
          theme={theme}
          user={user}
          onToggleTheme={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
          onLogout={handleLogout}
        />

        <main className="flex-1 overflow-y-auto p-4 sm:p-6">{renderContent()}</main>
      </div>
    </div>
  )
}

export default App
