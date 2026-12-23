import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { Alert, Badge, Button, Card, Container, Header, Main, Section, Spinner } from './ui'
import { useLocation, useNavigate } from 'react-router-dom'

export function ServicesAdminScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  [services, setServices] = useState<any>(null)
  [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  useEffect(() => {
    async function load() {
      try {
        const result = await run('services_status')
        setServices(result.ok ? result.services : null)
      } catch (e: any) {
        notify('error', errMessage(e))
      } finally {
        setLoading(false)
      }
    }
    load()
    const id = setInterval(load, 30000)
    return () => clearInterval(id)
  }, [run])

  if (loading) return <Spinner label="Chargement des services" />

  if (!services) return <Alert tone="error" title="Impossible de charger l'état des services" />

  return (
    <Container>
      <Header>
        <h2>Services et extensions</h2>
      </Header>

      <Section>
        <Badge tone={services.cloud_enabled ? 'success' : 'neutral'}>{services.cloud_enabled ? 'Cloud activé' : 'Cloud désactivé'}</Badge>
        <p>URL Hub : {services.hub_url || '—'}</p>
        <p>Agent ID : {services.agent_id || '—'}</p>
      </Section>

      <Section>
        <Badge tone={services.check_updates ? 'info' : 'neutral'}>{services.check_updates ? 'Vérifications activées' : 'Vérifications désactivées'}</Badge>
        <p>Dépôt : {services.update_repo || '—'}</p>
        <p>Consentement cloud : {String(services.cloud_consent)}</p>
      </Section>

      <Section>
        <Button variant="primary" onClick={() => navigate('/updates')}>Vérifier les mises à jour</Button>
      </Section>
    </Container>
  )
}