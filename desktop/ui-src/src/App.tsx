import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { AlertTriangle, RefreshCw } from 'lucide-react'
import logo from './assets/logo.png'
import { AppContext } from './lib/app-context'
import type { AppContextValue } from './lib/app-context'
import { call, waitForBridge } from './lib/bridge'
import { errMessage } from './lib/app-context'
import type { Bootstrap, PageId, ThemeMode } from './types'
import { PAGES, getPage } from './navigation/registry'
import { Header } from './components/Header'
import { UpdateBanner } from './components/UpdateBanner'
import { NotificationPrompt } from './components/NotificationPrompt'
import { ConfirmationsModal } from './components/ConfirmationsModal'
import { Onboarding } from './components/Onboarding'
import { ToastStack, useToasts } from './components/Toasts'
import { ErrorBoundary } from './components/ErrorBoundary'
import { Button, Spinner } from './components/ui'

type Phase = 'loading' | 'no-bridge' | 'error' | 'ready'

function applyTheme(theme: ThemeMode) {
  const root = document.documentElement
  root.classList.toggle('dark', theme === 'dark')
  root.style.colorScheme = theme
}

function readStoredPage(): PageId {
  try {
    const stored = window.localStorage.getItem('nemesis:page')
    if (stored && PAGES.some((p) => p.id === stored)) return stored as PageId
  } catch {
    // stockage local indisponible : page par défaut
  }
  return 'home'
}

function LoadingScreen({ label }: { label: string }) {
  return (
    <div className="h-full flex flex-col items-center justify-center gap-4 px-6" style={{ background: 'var(--bg-app)' }}>
      <div
        className="flex h-20 w-20 items-center justify-center rounded-[26px] overflow-hidden"
        style={{ background: 'var(--gradient-brand)', boxShadow: 'var(--shadow-glow)' }}
      >
        <img src={logo} alt="NEMESIS" className="h-[72px] w-[72px] object-contain robot-glow" />
      </div>
      <div className="text-lg font-bold tracking-tight" style={{ color: 'var(--text-primary)' }}>
        NEMESIS
      </div>
      <Spinner label={label} />
    </div>
  )
}

function BridgeProblem({ phase, error, onRetry }: { phase: Phase; error: string | null; onRetry: () => void }) {
  const noBridge = phase === 'no-bridge'
  return (
    <div className="h-full overflow-y-auto flex items-center justify-center p-5" style={{ background: 'var(--bg-app)' }}>
      <div className="card p-6 md:p-8 max-w-xl w-full">
        <div className="flex items-center gap-3 mb-4">
          <span
            className="flex h-11 w-11 items-center justify-center rounded-2xl shrink-0"
            style={{ background: 'var(--danger-soft)', color: 'var(--danger)' }}
          >
            <AlertTriangle size={22} />
          </span>
          <div>
            <h1 className="text-[17px] font-bold" style={{ color: 'var(--text-primary)' }}>
              {noBridge ? 'Interface Desktop non connectée' : 'Impossible de démarrer NEMESIS'}
            </h1>
            <p className="text-[12px]" style={{ color: 'var(--text-secondary)' }}>
              {noBridge
                ? "Cette page doit être ouverte par l'application NEMESIS (pont pywebview indisponible)."
                : 'Le noyau local a renvoyé une erreur pendant le chargement.'}
            </p>
          </div>
        </div>

        {error && (
          <pre className="code-block mb-4 max-h-48 overflow-y-auto whitespace-pre-wrap">{error}</pre>
        )}

        {noBridge && (
          <div className="space-y-3 text-[12.5px] leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
            <p>Pour lancer NEMESIS correctement :</p>
            <ul className="space-y-2">
              <li className="flex gap-2">
                <span className="font-mono-code text-[11px] px-1.5 py-0.5 rounded" style={{ background: 'var(--bg-elevated)', color: 'var(--accent)' }}>1</span>
                <span>
                  Depuis les sources : <span className="font-mono-code text-[11.5px]">desktop\.venv\Scripts\python.exe -m nemesis</span> (dossier{' '}
                  <span className="font-mono-code text-[11.5px]">desktop/</span>)
                </span>
              </li>
              <li className="flex gap-2">
                <span className="font-mono-code text-[11px] px-1.5 py-0.5 rounded" style={{ background: 'var(--bg-elevated)', color: 'var(--accent)' }}>2</span>
                <span>Ou lancez l'installateur Windows NEMESIS et ouvrez l'application depuis le raccourci.</span>
              </li>
              <li className="flex gap-2">
                <span className="font-mono-code text-[11px] px-1.5 py-0.5 rounded" style={{ background: 'var(--bg-elevated)', color: 'var(--accent)' }}>3</span>
                <span>
                  En développement UI uniquement : définissez <span className="font-mono-code text-[11.5px]">NEMESIS_UI_DEV_URL</span> puis lancez{' '}
                  <span className="font-mono-code text-[11.5px]">python -m nemesis</span> pour que le pont soit injecté.
                </span>
              </li>
            </ul>
          </div>
        )}

        <div className="flex flex-wrap gap-2 mt-5">
          <Button variant="primary" icon={RefreshCw} onClick={onRetry}>
            Réessayer
          </Button>
        </div>
        <p className="hint mt-4">
          Le mode local n'utilise aucun port réseau ni serveur local : l'interface communique directement avec le noyau Python via le pont sécurisé de la fenêtre.
        </p>
      </div>
    </div>
  )
}

function DesktopApp() {
  const [phase, setPhase] = useState<Phase>('loading')
  const [boot, setBoot] = useState<Bootstrap | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [page, setPage] = useState<PageId>(() => readStoredPage())
  const [confirmationsOpen, setConfirmationsOpen] = useState(false)
  const { toasts, notify, dismiss: dismissToast } = useToasts()
  const bootRef = useRef<Bootstrap | null>(null)
  bootRef.current = boot

  const loadInitial = useCallback(async () => {
    setPhase('loading')
    setError(null)
    const ready = await waitForBridge(9000)
    if (!ready) {
      setPhase('no-bridge')
      return
    }
    try {
      const data = await call<Bootstrap>('get_bootstrap')
      setBoot(data)
      applyTheme(data.config.theme)
      if (data.services.update.updated_from) notify('success', `NEMESIS est à jour : version ${data.app.version}.`)
      setPhase('ready')
    } catch (e) {
      setError(errMessage(e))
      setPhase('error')
    }
  }, [])

  useEffect(() => {
    void loadInitial()
  }, [loadInitial])

  // Sonde le pont tant qu'il n'est pas disponible (démarrage pywebview parfois progressif).
  useEffect(() => {
    if (phase !== 'no-bridge') return
    const timer = window.setInterval(async () => {
      const ready = await waitForBridge(1200)
      if (ready) {
        window.clearInterval(timer)
        void loadInitial()
      }
    }, 3500)
    return () => window.clearInterval(timer)
  }, [phase, loadInitial])

  const refresh = useCallback(async (): Promise<Bootstrap | null> => {
    try {
      const data = await call<Bootstrap>('get_bootstrap')
      setBoot(data)
      setPhase('ready')
      setError(null)
      return data
    } catch (e) {
      notify('error', `Actualisation impossible : ${errMessage(e)}`)
      return null
    }
  }, [notify])

  // Actualisation périodique douce (état local, aucune requête réseau).
  useEffect(() => {
    if (phase !== 'ready') return
    let cancelled = false
    const tick = async () => {
      if (cancelled || document.visibilityState === 'hidden') return
      if (document.querySelector('.modal-backdrop')) return
      try {
        const data = await call<Bootstrap>('get_bootstrap')
        if (!cancelled) setBoot(data)
      } catch {
        // silencieux : la prochaine actualisation manuelle ou le prochain tick réessaiera
      }
    }
    const timer = window.setInterval(() => { void tick() }, 15000)
    const onFocus = () => { void tick() }
    window.addEventListener('focus', onFocus)
    window.addEventListener('nemesis:refresh', onFocus)
    return () => {
      cancelled = true
      window.clearInterval(timer)
      window.removeEventListener('focus', onFocus)
      window.removeEventListener('nemesis:refresh', onFocus)
    }
  }, [phase])

  useEffect(() => {
    if (boot) applyTheme(boot.config.theme)
  }, [boot?.config.theme])

  const navigate = useCallback((next: PageId) => {
    setPage(next)
    try {
      window.localStorage.setItem('nemesis:page', next)
    } catch {
      // stockage local indisponible : navigation valable pour la session
    }
  }, [])

  useEffect(() => {
    const main = document.getElementById('nemesis-main')
    if (main) main.scrollTop = 0
  }, [page])

  const setTheme = useCallback(
    async (theme: ThemeMode) => {
      const previous = bootRef.current?.config.theme
      if (previous === theme) return
      applyTheme(theme)
      setBoot((prev) => (prev ? { ...prev, config: { ...prev.config, theme } } : prev))
      try {
        await call('update_settings', { theme })
      } catch (e) {
        if (previous) {
          applyTheme(previous)
          setBoot((prev) => (prev ? { ...prev, config: { ...prev.config, theme: previous } } : prev))
        }
        notify('error', errMessage(e))
      }
    },
    [notify]
  )

  const openConfirmations = useCallback(() => setConfirmationsOpen(true), [])

  const contextValue = useMemo<AppContextValue | null>(() => {
    if (!boot) return null
    return { boot, refresh, notify, navigate, openConfirmations, setTheme }
  }, [boot, refresh, notify, navigate, openConfirmations, setTheme])

  if (phase === 'loading') {
    return <LoadingScreen label="Chargement du noyau local…" />
  }

  if (phase === 'no-bridge' || phase === 'error' || !boot || !contextValue) {
    return <BridgeProblem phase={phase} error={error} onRetry={() => void loadInitial()} />
  }

  const pageDef = getPage(page)
  const PageComponent = pageDef.component
  const showOnboarding = !boot.onboarding_completed

  return (
    <AppContext.Provider value={contextValue}>
      {showOnboarding ? (
        <Onboarding />
      ) : (
        <div className="h-full flex flex-col overflow-hidden" style={{ background: 'var(--bg-app)' }}>
          <Header page={page} />
          <UpdateBanner />
          <NotificationPrompt />
          <main id="nemesis-main" className="flex-1 overflow-y-auto px-4 md:px-6 py-5 md:py-7">
            <div className="mx-auto w-full max-w-[1280px] fade-in" key={page}>
              {pageDef.title && (
                <div className="page-head">
                  <h1>{pageDef.title}</h1>
                  <p>{pageDef.subtitle}</p>
                </div>
              )}
              <PageComponent />
            </div>
          </main>
        </div>
      )}

      <ConfirmationsModal open={confirmationsOpen} onClose={() => setConfirmationsOpen(false)} />
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
    </AppContext.Provider>
  )
}

export default function App() {
  return (
    <ErrorBoundary>
      <DesktopApp />
    </ErrorBoundary>
  )
}
