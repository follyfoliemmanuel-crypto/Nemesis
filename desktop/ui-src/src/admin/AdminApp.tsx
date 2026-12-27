import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { ComponentType } from 'react'
import type { LucideIcon } from 'lucide-react'
import { Activity, BrainCircuit, Database, Download, KeyRound, LayoutDashboard, Lock, Plug, ShieldCheck, SlidersHorizontal, Users } from 'lucide-react'
import logo from '../assets/logo.png'
import { ToastStack, useToasts } from '../components/Toasts'
import { ErrorBoundary } from '../components/ErrorBoundary'
import { call, waitForBridge } from '../lib/bridge'
import { AdminBridgeProblem, AdminLoadingScreen, ChangePasswordModal, EnrollmentScreen, LoginScreen, ReauthModal, RecoverScreen } from './AuthScreens'
import { AdminContext, errMessage, isAuthError, isReauthError } from './context'
import type { AdminContextValue } from './context'
import type { EnrollmentStatus, RuntimeInfo, SessionStatus } from './types'
import { OverviewScreen } from './screens/Overview'
import { AIScreen } from './screens/AI'
import { ConnectionsScreen } from './screens/Connections'
import { UpdatesScreen } from './screens/Updates'
import { PermissionsScreen } from './screens/Permissions'
import { JournalScreen } from './screens/Journal'
import { DatabaseScreen } from './screens/Database'
import { ProfilesScreen } from './screens/Profiles'
import { ModulesScreen } from './screens/Modules'

type Phase = 'loading' | 'problem' | 'enroll' | 'login' | 'recover' | 'ready'

interface AdminPage {
  id: string
  label: string
  icon: LucideIcon
  component: ComponentType
}

const NAV: Array<{ label: string; pages: AdminPage[] }> = [
  { label: '', pages: [{ id: 'overview', label: 'Vue d’ensemble', icon: LayoutDashboard, component: OverviewScreen }] },
  {
    label: 'Configuration',
    pages: [
      { id: 'ai', label: 'IA et clés API', icon: BrainCircuit, component: AIScreen },
      { id: 'connections', label: 'Connexions', icon: Plug, component: ConnectionsScreen },
      { id: 'updates', label: 'Mises à jour', icon: Download, component: UpdatesScreen },
    ],
  },
  {
    label: 'Contrôle',
    pages: [
      { id: 'permissions', label: 'Autorisations', icon: ShieldCheck, component: PermissionsScreen },
      { id: 'journal', label: 'Journal', icon: Activity, component: JournalScreen },
    ],
  },
  {
    label: 'Système',
    pages: [
      { id: 'profiles', label: 'Profils', icon: Users, component: ProfilesScreen },
      { id: 'database', label: 'Base de données', icon: Database, component: DatabaseScreen },
      { id: 'modules', label: 'Modules', icon: SlidersHorizontal, component: ModulesScreen },
    ],
  },
]
const PAGES = NAV.flatMap((group) => group.pages)

interface ReauthRequest {
  promise: Promise<void>
  resolve: () => void
  reject: (error: Error) => void
}

function AdminPortal() {
  const [phase, setPhase] = useState<Phase>('loading')
  const [problem, setProblem] = useState('')
  const [runtime, setRuntime] = useState<RuntimeInfo | null>(null)
  const [status, setStatus] = useState<SessionStatus | null>(null)
  const [lastUser, setLastUser] = useState('')
  const [page, setPage] = useState('overview')
  const [reauthOpen, setReauthOpen] = useState(false)
  const [passwordOpen, setPasswordOpen] = useState(false)
  const reauth = useRef<ReauthRequest | null>(null)
  const { toasts, notify, dismiss } = useToasts()

  const endSession = useCallback(() => {
    reauth.current?.reject(new Error('Session terminée.'))
    reauth.current = null
    setReauthOpen(false)
    setPasswordOpen(false)
    setStatus(null)
    setPhase('login')
  }, [])

  const start = useCallback(async () => {
    setPhase('loading')
    if (!(await waitForBridge(9000))) {
      setProblem('Pont pywebview indisponible.')
      setPhase('problem')
      return
    }
    try {
      const [info, enrollment] = await Promise.all([
        call<RuntimeInfo>('runtime_info'),
        call<EnrollmentStatus>('enrollment_status'),
      ])
      setRuntime(info)
      setPhase(enrollment.requires_enrollment ? 'enroll' : 'login')
    } catch (e) {
      setProblem(errMessage(e))
      setPhase('problem')
    }
  }, [])

  useEffect(() => {
    void start()
  }, [start])

  const refreshSession = useCallback(async (): Promise<SessionStatus | null> => {
    try {
      const next = await call<SessionStatus>('session_status')
      if (!next.authenticated) {
        endSession()
        return null
      }
      setStatus(next)
      return next
    } catch {
      return null
    }
  }, [endSession])

  const enter = useCallback(async () => {
    const next = await refreshSession()
    if (!next?.user) return
    setLastUser(next.user.username)
    setPage('overview')
    setPhase('ready')
  }, [refreshSession])

  // Lecture passive : ce contrôle ne prolonge pas la session.
  useEffect(() => {
    if (phase !== 'ready') return
    const timer = window.setInterval(async () => {
      if ((await refreshSession()) === null) notify('info', 'Session fermée après inactivité.')
    }, 15000)
    return () => window.clearInterval(timer)
  }, [phase, refreshSession, notify])

  const askIdentity = useCallback((): Promise<void> => {
    if (!reauth.current) {
      let resolve = () => {}
      let reject: (error: Error) => void = () => {}
      const promise = new Promise<void>((ok, ko) => {
        resolve = ok
        reject = ko
      })
      promise.catch(() => {})
      reauth.current = { promise, resolve, reject }
      setReauthOpen(true)
    }
    return reauth.current.promise
  }, [])

  const run = useCallback(
    async <T,>(method: string, ...args: unknown[]): Promise<T> => {
      try {
        return await call<T>(method, ...args)
      } catch (e) {
        const message = errMessage(e)
        // « Réauthentification requise » contient « authentification requise » : à tester en premier.
        if (isReauthError(message)) {
          await askIdentity()
          return call<T>(method, ...args)
        }
        if (isAuthError(message)) {
          endSession()
          notify('info', 'Session fermée. Reconnecte-toi.')
        }
        throw e
      }
    },
    [askIdentity, endSession, notify]
  )

  const lock = useCallback(async () => {
    try {
      await call('lock')
    } finally {
      endSession()
    }
  }, [endSession])

  const logout = useCallback(async () => {
    try {
      await call('logout')
    } finally {
      endSession()
    }
  }, [endSession])

  const value = useMemo<AdminContextValue | null>(() => {
    if (!runtime || !status?.user) return null
    return {
      runtime,
      user: status.user,
      session: status.session ?? null,
      sessionStatus: status,
      reauthWindowSeconds: status.reauth_window_seconds ?? 120,
      run,
      notify,
      refreshSession,
      openReauth: () => void askIdentity().catch(() => {}),
      openChangePassword: () => setPasswordOpen(true),
      navigate: setPage,
      lock,
      logout,
    }
  }, [runtime, status, run, notify, refreshSession, askIdentity, lock, logout])

  const closeReauth = () => {
    reauth.current?.reject(new Error('Réauthentification requise pour cette opération.'))
    reauth.current = null
    setReauthOpen(false)
  }

  let content
  if (phase === 'loading') content = <AdminLoadingScreen label="Chargement…" />
  else if (phase === 'problem') content = <AdminBridgeProblem message={problem} onRetry={() => void start()} />
  else if (phase === 'enroll') {
    content = (
      <EnrollmentScreen
        onEnrolled={() => {
          notify('success', 'Compte administrateur créé. Connecte-toi avec le prochain code de ton application.')
          setPhase('login')
        }}
      />
    )
  } else if (phase === 'recover') {
    content = (
      <RecoverScreen
        onBack={() => setPhase('login')}
        onDone={(username) => {
          setLastUser(username)
          notify('success', 'Accès rétabli. Connecte-toi avec ton nouveau mot de passe.')
          setPhase('login')
        }}
      />
    )
  } else if (phase === 'login' || !value) {
    content = <LoginScreen initialUsername={lastUser} onAuthenticated={() => void enter()} onRecover={() => setPhase('recover')} />
  } else {
    const Current = (PAGES.find((item) => item.id === page) || PAGES[0]).component
    content = (
      <AdminContext.Provider value={value}>
        <div className="admin-shell">
          <aside className="admin-side">
            <div className="flex items-center gap-2.5 px-3">
              <img src={logo} alt="" className="h-8 w-8 object-contain" />
              <div className="min-w-0">
                <div className="font-bold leading-tight">NEMESIS</div>
                <div className="text-[12px]" style={{ color: 'var(--accent)' }}>Administration</div>
              </div>
            </div>
            <nav className="flex-1 pt-3" aria-label="Administration">
              {NAV.map((group) => (
                <div key={group.label || 'main'}>
                  {group.label && <h2>{group.label}</h2>}
                  {group.pages.map(({ id, label, icon: Icon }) => (
                    <button key={id} type="button" className="admin-link" aria-current={id === page ? 'page' : undefined} onClick={() => setPage(id)}>
                      <Icon size={16} /> {label}
                    </button>
                  ))}
                </div>
              ))}
            </nav>
            <div className="pt-4">
              <div className="px-3 pb-2 text-[12px] truncate" style={{ color: 'var(--text-secondary)' }}>
                {value.user.display_name || value.user.username}
              </div>
              <button type="button" className="admin-link" onClick={value.openChangePassword}>
                <KeyRound size={16} /> Mot de passe
              </button>
              <button type="button" className="admin-link" onClick={() => void lock()}>
                <Lock size={16} /> Verrouiller
              </button>
            </div>
          </aside>
          <main className="admin-main">
            <Current key={page} />
          </main>
        </div>
        {reauthOpen && (
          <ReauthModal
            windowSeconds={value.reauthWindowSeconds}
            onClose={closeReauth}
            onSuccess={() => {
              reauth.current?.resolve()
              reauth.current = null
              setReauthOpen(false)
              void refreshSession()
            }}
          />
        )}
        {passwordOpen && (
          <ChangePasswordModal
            onClose={() => setPasswordOpen(false)}
            onChanged={() => {
              endSession()
              notify('success', 'Mot de passe changé. Reconnecte-toi.')
            }}
          />
        )}
      </AdminContext.Provider>
    )
  }

  return (
    <>
      {content}
      <ToastStack toasts={toasts} onDismiss={dismiss} />
    </>
  )
}

export function AdminApp() {
  return (
    <ErrorBoundary>
      <AdminPortal />
    </ErrorBoundary>
  )
}
