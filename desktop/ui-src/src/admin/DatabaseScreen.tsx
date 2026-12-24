import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { useLocation, useNavigate } from 'react-router-dom'
import { errMessage } from './context'

export function DatabaseScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  const { notify } = useAdmin()
  const navigate = useNavigate()

  const [status, setStatus] = useState<'online' | 'offline'>('offline')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    async function load() {
      try {
        const result = await run('db_status')
        if (result.ok) {
          setStatus(result.online ? 'online' : 'offline')
        }
      } catch (e: any) {
        notify('error', errMessage(e))
      } finally {
        setLoading(false)
      }
    }
    load()
    const id = setInterval(load, 15000)
    return () => clearInterval(id)
  }, [run])

  if (loading) return <div className="p-4 text-center">Chargement de l'état de la base de données...</div>

  return (
    <div className="bg-[var(--bg-elevated)] rounded-lg p-6">
      <h2 className="text-xl font-bold mb-4">État de la base de données</h2>
      <div className="flex items-center gap-4">
        <span className={`inline-flex items-center gap-2 rounded px-3 py-1.5 text-sm ${status === 'online' ? 'bg-[var(--success)] text-[var(--success)]' : 'bg-[var(--error)] text-[var(--error)]'}`}>
          {status === 'online' ? <span className="material-symbols-outlined">check_circle</span> : <span className="material-symbols-outlined">error</span>}
          {status === 'online' ? 'En ligne' : 'Hors ligne'}
        </span>
        <div>
          <p className="text-base font-medium" style={{ color: 'var(--text-primary)' }}>Status</p>
          <p className="text-sm text-[var(--text-muted)]">Base de données {status === 'online' ? 'connectée' : 'déconnectée'}</p>
        </div>
      </div>
    </div>
  )
}