import { useState } from 'react'
import { Download } from 'lucide-react'
import { call } from '../lib/bridge'
import { errMessage, useApp } from '../lib/app-context'
import { Button } from './ui'

/** Annonce d'une nouvelle version de NEMESIS. « Plus tard » la masque jusqu'à la prochaine ouverture. */
export function UpdateBanner() {
  const { boot, notify } = useApp()
  const [hidden, setHidden] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const { update_available: available, latest_version: version, installable } = boot.services.update
  if (!available || !version || hidden === version) return null

  const install = async () => {
    setBusy(true)
    try {
      await call('install_app_update')
      notify('success', 'Mise à jour vérifiée. NEMESIS se ferme, s’installe, puis se rouvre.')
    } catch (e) {
      notify('error', errMessage(e))
      setBusy(false)
    }
  }

  return (
    <div className="update-banner" role="status">
      <Download size={18} aria-hidden />
      <span>
        <strong>NEMESIS {version} est disponible.</strong> Tu utilises la version {boot.app.version}.
        {busy && ' Téléchargement en cours…'}
        {!installable && ' Son installateur n’est pas encore publié.'}
      </span>
      {installable && <Button size="sm" variant="primary" loading={busy} onClick={() => void install()}>Installer maintenant</Button>}
      <Button size="sm" variant="ghost" disabled={busy} onClick={() => setHidden(version)}>Plus tard</Button>
    </div>
  )
}
