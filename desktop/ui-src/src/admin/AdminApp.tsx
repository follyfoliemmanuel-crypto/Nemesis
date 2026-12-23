import { useEffect } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { errMessage } from './context'
import { useAdmin } from './context'
import { LoginScreen } from './AuthScreens'
import { EnrollmentScreen } from './AuthScreens'
import { RecoverScreen } from './AuthScreens'
import { DashboardScreen } from './DashboardScreen'

export function AdminApp() {
  const { run, notify, refreshSession, lock, logout } = useAdmin()
  const navigate = useNavigate()
  const location = useLocation()

  // Protect admin routes: require authentication
  useEffect(() => {
    run('session_status').then((status: any) => {
      if (!status.authenticated) {
        const path = location.pathname
        if (!path.startsWith('/login') && !path.startsWith('/enroll') && !path.startsWith('/recover')) {
          notify('error', 'Session administrateur expirée — retour à la connexion')
          navigate('/login')
        }
      }
    }).catch(() => {
      navigate('/login')
    })
  }, [run, location, navigate])

  return (
    <div className="min-h-screen bg-[var(--bg-app)] text-[var(--text-primary)]">
      <div className="flex h-12 w-12 items-center justify-center rounded-2xl overflow-hidden shrink-0" style={{ background: 'var(--gradient-brand)', boxShadow: 'var(--shadow-glow)' }}>
        <img src="/logo.png" alt="" className="h-10 w-10 object-contain" />
      </div>
      <h1 className="text-2xl font-bold">NEMESIS ADMIN</h1>
      <nav className="ml-4">
        <a href="/" className={location.pathname === '/' ? 'text-[var(--accent)]' : 'text-[var(--text-secondary)]'}>Tableau de bord</a>
        <a href="/login" className={location.pathname === '/login' ? 'text-[var(--accent)]' : 'text-[var(--text-secondary)]'}>Connexion</a>
        <a href="/enroll" className={location.pathname === '/enroll' ? 'text-[var(--accent)]' : 'text-[var(--text-secondary)]'}>Enrôlement</a>
        <a href="/recover" className={location.pathname === '/recover' ? 'text-[var(--accent)]' : 'text-[var(--text-secondary)]'}>Récupération</a>
      </nav>
      <div className="mt-6">
        {location.pathname === '/login' && <LoginScreen onAuthenticated={() => navigate('/')} onRecover={() => navigate('/recover')} />}
        {location.pathname === '/enroll' && <EnrollmentScreen onEnrolled={() => navigate('/')} />}
        {location.pathname === '/recover' && <RecoverScreen onDone={(u: string) => navigate('/')} onBack={() => navigate('/login')} />}
        {location.pathname === '/' && <DashboardScreen run={run} refreshSession={refreshSession} />}
      </div>
    </div>
  )
}