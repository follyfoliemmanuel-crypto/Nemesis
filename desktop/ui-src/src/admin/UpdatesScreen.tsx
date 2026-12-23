import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { Alert, Badge, Button, Card, Container, Header, Main, Section, Spinner } from './ui'
import { useLocation, useNavigate } from 'react-router-dom'

export function UpdatesScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  [status, setStatus] = useState<any>(null)
  [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  useEffect(() => {
    async function load() {
      try {
        const result = await run('updates_status')
        setStatus(result.ok ? result : null)
      } catch (e: any) {
        notify('error', errMessage(e))
      } finally {
        setLoading(false)
      }
    }
    load()
    const id = setInterval(load, 60000)
    return () => clearInterval(id)
  }, [run])

  if (loading) return <Spinner label="Chargement des mises à jour" />

  if (!status) return <Alert tone="error" title="Impossible de charger l'état des mises à jour" />

  return (
    <Container>
      <Header>
        <h2>Mises à jour</h2>
      </Header>

      <Section>
        <p>Version actuelle : {status.current_version}</p>
        <p>Vérifications : {String(status.check_updates)}</p>
        <p>Dépôt : {status.update_repo || '—'}</p>
      </Section>

      {status.latest && (
        <Section>
          <p>Dernière version : {status.latest.latest_version || '—'}</p>
          <p>{status.latest.notes || '—'}</p>
          {status.latest.update_available && (
            <Button variant="primary" onClick={() => navigate('/download')}>Télécharger la mise à jour</Button>
          )}
        </Section>
      )}
    </Container>
  )
}