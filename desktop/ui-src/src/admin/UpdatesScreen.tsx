import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { useLocation, useNavigate } from 'react-router-dom'
import { errMessage } from './context'

export function UpdatesScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  const { notify } = useAdmin()
  const navigate = useNavigate()

  const [status, setStatus] = useState<'online' | 'offline'>('offline')
  const [loading, setLoading] = useState(true)
  const [currentVersion, setCurrentVersion] = useState<string>('')
  const [latestVersion, setLatestVersion] = useState<string>('')

  const load = async () => {
    try {
      const result = await run('updates_check')
      if (result.ok) {
        setStatus(result.online ? 'online' : 'offline')
        if (result.current_version) setCurrentVersion(result.current_version)
        if (result.latest_version) setLatestVersion(result.latest_version)
      }
    } catch (e: any) {
      notify('error', errMessage(e))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
    const id = setInterval(load, 15000)
    return () => clearInterval(id)
  }, [])

  if (loading) return <div className="p-4 text-center">Vérification des mises à jour...</div>

  return (
    <div className="bg-[var(--bg-elevated)] rounded-lg p-6">
      <h2 className="text-xl font-bold mb-4">Mises à jour</h2>
      <div className="flex items-center gap-4 mb-4">
        <span className={`inline-flex items-center gap-2 rounded px-3 py-1.5 text-sm ${status === 'online' ? 'bg-[var(--success)] text-[var(--success)]' : 'bg-[var(--error)] text-[var(--error)]'}`}>
          {status === 'online' ? <span className="material-symbols-outlined">check_circle</span> : <span className="material-symbols-outlined">error</span>}
          {status === 'online' ? 'En ligne' : 'Hors ligne'}
        </span>
        <div>
          <p className="text-base font-medium" style={{ color: 'var(--text-primary)' }}>Version actuelle</p>
          <p className="text-sm text-[var(--text-muted)]">{currentVersion || '—'}</p>
        </div>
        <div>
          <p className="text-base font-medium" style={{ color: 'var(--text-primary)' }}>Version disponible</p>
          <p className="text-sm text-[var(--text-muted)]">{latestVersion || '—'}</p>
        </div>
      </div>
      <button className="btn btn-primary" onClick={load}>Vérifier les mises à jour</button>
    </div>
  )
}