import { Component, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { ErrorInfo, ReactNode } from 'react'
import { AlertTriangle, CheckCircle2, Info, RefreshCw, X, XCircle } from 'lucide-react'
import logo from './assets/logo.png'
import { AppContext } from './lib/app-context'
import type { AppContextValue, ToastType } from './lib/app-context'
import { call, waitForBridge } from './lib/bridge'
import { errMessage } from './lib/app-context'
import type { Bootstrap, OzToast, PageId, ThemeMode } from './types'
import { PAGES, getPage } from './navigation/registry'
import { Sidebar } from './components/Sidebar'
import { Topbar } from './components/Topbar'
import { ConfirmationsModal } from './components/ConfirmationsModal'
import { Onboarding } from './components/Onboarding'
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
  return 'dashboard'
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

const TOAST_STYLES: Record<ToastType, { color: string; border: string; Icon: typeof Info }> = {
  success: { color: 'var(--success)', border: 'color-mix(in srgb, var(--success) 30%, transparent)', Icon: CheckCircle2 },
  error: { color: 'var(--danger)', border: 'color-mix(in srgb, var(--danger) 32%, transparent)', Icon: XCircle },
  warning: { color: 'var(--warning)', border: 'color-mix(in srgb, var(--warning) 32%, transparent)', Icon: AlertTriangle },
  info: { color: 'var(--info)', border: 'color-mix(in srgb, var(--info) 30%, transparent)', Icon: Info },
}

function ToastStack({ toasts, onDismiss }: { toasts: OzToast[]; onDismiss: (id: number) => void }) {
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

class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  constructor(props: { children: ReactNode }) {
    super(props)
    this.state = { error: null }
  }

  static getDerivedStateFromError(error: Error) {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    // Journalisé uniquement côté interface ; aucune donnée n'est envoyée.
    console.error('Erreur interface NEMESIS', error, info)
  }

  render() {
    if (this.state.error) {
      return (
        <div className="h-full overflow-y-auto flex items-center justify-center p-5" style={{ background: 'var(--bg-app)' }}>
          <div className="card p-6 max-w-lg w-full">
            <div className="flex items-center gap-3 mb-3">
              <span className="flex h-10 w-10 items-center justify-center rounded-xl" style={{ background: 'var(--danger-soft)', color: 'var(--danger)' }}>
                <AlertTriangle size={19} />
              </span>
              <h1 className="text-[16px] font-bold" style={{ color: 'var(--text-primary)' }}>Une erreur d'affichage est survenue</h1>
            </div>
            <p className="text-[12.5px] mb-3" style={{ color: 'var(--text-secondary)' }}>
              Vos fichiers, règles et données locales ne sont pas affectés. Rechargez l'interface pour continuer.
            </p>
            <pre className="code-block mb-4 max-h-40 overflow-y-auto whitespace-pre-wrap">{this.state.error.message}</pre>
            <Button variant="primary" icon={RefreshCw} onClick={() => window.location.reload()}>
              Recharger l'interface
            </Button>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}

function DesktopApp() {
  const [phase, setPhase] = useState<Phase>('loading')
  const [boot, setBoot] = useState<Bootstrap | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [page, setPage] = useState<PageId>(() => readStoredPage())
  const [mobileOpen, setMobileOpen] = useState(false)
  const [confirmationsOpen, setConfirmationsOpen] = useState(false)
  const [toasts, setToasts] = useState<OzToast[]>([])
  const toastId = useRef(0)
  const timers = useRef<number[]>([])
  const bootRef = useRef<Bootstrap | null>(null)
  bootRef.current = boot

  const dismissToast = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id))
  }, [])

  const notify = useCallback((type: ToastType, message: string) => {
    if (!message) return
    const id = ++toastId.current
    setToasts((prev) => [...prev.slice(-3), { id, type, message }])
    const ttl = type === 'error' ? 8000 : type === 'warning' ? 6500 : 4500
    const timer = window.setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id))
    }, ttl)
    timers.current.push(timer)
  }, [])

  useEffect(() => {
    return () => {
      timers.current.forEach((timer) => window.clearTimeout(timer))
      timers.current = []
    }
  }, [])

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
    return () => {
      cancelled = true
      window.clearInterval(timer)
      window.removeEventListener('focus', onFocus)
    }
  }, [phase])

  useEffect(() => {
    if (boot) applyTheme(boot.config.theme)
  }, [boot?.config.theme])

  const navigate = useCallback((next: PageId) => {
    setPage(next)
    setMobileOpen(false)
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
        <div className="h-full flex overflow-hidden" style={{ background: 'var(--bg-app)' }}>
          <Sidebar page={page} onNavigate={navigate} mobileOpen={mobileOpen} onCloseMobile={() => setMobileOpen(false)} />
          <div className="flex-1 min-w-0 flex flex-col h-full">
            <Topbar page={pageDef} onMenu={() => setMobileOpen(true)} />
            <main id="nemesis-main" className="flex-1 overflow-y-auto px-4 md:px-6 py-4 md:py-6">
              <div className="mx-auto w-full max-w-[1560px]" key={page}>
                <div className="fade-in">
                  <PageComponent />
                </div>
              </div>
            </main>
          </div>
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
