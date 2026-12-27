import { useState } from 'react'
import { BellRing } from 'lucide-react'
import { call } from '../lib/bridge'
import { errMessage, useApp } from '../lib/app-context'
import { Button, Modal, SwitchRow } from './ui'

/** Question posée une seule fois. Fermer sans choisir la repose à la prochaine ouverture. */
export function NotificationPrompt() {
  const { boot, refresh, notify } = useApp()
  const [closed, setClosed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [autostart, setAutostart] = useState(true)
  if (closed || boot.notifications.state !== 'ask') return null

  const answer = async (enabled: boolean) => {
    setBusy(true)
    try {
      if (enabled && autostart && !boot.autostart_enabled) await call('update_settings', { autostart: true })
      await call('set_notifications', enabled)
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
      setBusy(false)
    }
  }

  return (
    <Modal
      size="sm"
      title="Autoriser les notifications ?"
      onClose={() => setClosed(true)}
      footer={
        <>
          <Button variant="ghost" disabled={busy} onClick={() => void answer(false)}>Non merci</Button>
          <Button variant="primary" icon={BellRing} loading={busy} onClick={() => void answer(true)}>Autoriser</Button>
        </>
      }
    >
      <p>NEMESIS peut t’envoyer une notification Windows quand :</p>
      <ul className="prompt-list">
        <li>une nouvelle version est disponible ;</li>
        <li>une automatisation attend ton accord ;</li>
        <li>une de tes règles t’envoie un message.</li>
      </ul>
      {!boot.autostart_enabled && (
        <SwitchRow
          title="Lancer NEMESIS avec Windows"
          description="Il reste discret près de l’horloge. Fermé, il ne peut pas te prévenir."
          checked={autostart}
          onChange={setAutostart}
          disabled={busy}
        />
      )}
      <p className="home-hint">Tu peux changer d’avis à tout moment dans les Réglages.</p>
    </Modal>
  )
}
