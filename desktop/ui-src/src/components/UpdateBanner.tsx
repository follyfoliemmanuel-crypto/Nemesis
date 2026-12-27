import { useCallback, useEffect, useRef, useState } from 'react'
import { Download } from 'lucide-react'
import logo from '../assets/logo.png'
import { call } from '../lib/bridge'
import { errMessage, useApp } from '../lib/app-context'
import { Button } from './ui'

interface Progress {
  phase: 'idle' | 'download' | 'verify' | 'prepare' | 'restart'
  received: number
  total: number
}

const START: Progress = { phase: 'download', received: 0, total: 0 }
const mb = (bytes: number) => (bytes / 1048576).toFixed(1).replace('.', ',')

function phaseText({ phase, received, total }: Progress): string {
  if (phase === 'verify') return 'Vérification du fichier…'
  if (phase === 'prepare') return 'Préparation de l’installation…'
  if (phase === 'restart') return 'NEMESIS va se fermer, s’installer et se rouvrir.'
  return total ? `Téléchargement… ${mb(received)} sur ${mb(total)} Mo` : 'Téléchargement…'
}

/** Annonce d'une nouvelle version, puis écran de mise à jour. Lancé aussi depuis les Réglages. */
export function UpdateBanner() {
  const { boot, notify } = useApp()
  const [hidden, setHidden] = useState<string | null>(null)
  const [progress, setProgress] = useState<Progress | null>(null)
  const running = useRef(false)
  const { update_available: available, latest_version: version, installable } = boot.services.update

  const install = useCallback(async () => {
    if (running.current) return
    running.current = true
    setProgress(START)
    const timer = window.setInterval(() => {
      void call<Progress>('update_progress')
        .then((next) => { if (running.current && next.phase !== 'idle') setProgress(next) })
        .catch(() => undefined)
    }, 400)
    try {
      await call('install_app_update')
      setProgress({ phase: 'restart', received: 1, total: 1 })
    } catch (e) {
      notify('error', errMessage(e))
      running.current = false
      setProgress(null)
    } finally {
      window.clearInterval(timer)
    }
  }, [notify])

  useEffect(() => {
    const start = () => { void install() }
    window.addEventListener('nemesis:update', start)
    return () => window.removeEventListener('nemesis:update', start)
  }, [install])

  if (progress) {
    const percent = progress.phase === 'download'
      ? (progress.total ? Math.floor((progress.received * 100) / progress.total) : 0)
      : 100
    return (
      <div className="update-screen" role="dialog" aria-modal="true" aria-label="Mise à jour de NEMESIS">
        <div className="update-card">
          <img src={logo} alt="" />
          <h2>Mise à jour vers la version {version}</h2>
          <p role="status">{phaseText(progress)}</p>
          <div className="update-bar" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent}>
            <i style={{ width: `${percent}%` }} />
          </div>
          <strong>{percent} %</strong>
        </div>
      </div>
    )
  }

  if (!available || !version || !installable || hidden === version) return null
  return (
    <div className="update-banner" role="status">
      <Download size={18} aria-hidden />
      <span>
        <strong>NEMESIS {version} est disponible.</strong> Tu utilises la version {boot.app.version}.
      </span>
      <Button size="sm" variant="primary" onClick={() => void install()}>Mettre à jour</Button>
      <Button size="sm" variant="ghost" onClick={() => setHidden(version)}>Plus tard</Button>
    </div>
  )
}
