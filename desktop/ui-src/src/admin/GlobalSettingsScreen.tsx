import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { Alert, Badge, Button, Card, Container, Header, Main, Section, Spinner, Table } from './ui'
import { useLocation, useNavigate } from 'react-router-dom'

export function GlobalSettingsScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  [settings, setSettings] = useState<any>({})
  [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  useEffect(() => {
    async function load() {
      try {
        const result = await run('get_global_settings')
        setSettings(result.ok ? result.settings : {})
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

  if (loading) return <Spinner label="Chargement des paramètres globaux" />

  return (
    <Container>
      <Header>
        <h2>Paramètres globaux</h2>
      </Header>

      <Section>
        <Table>
          <thead>
            <tr>
              <th>Paramètre</th>
              <th>Valeur</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(settings).map(([key, value]) => (
              <tr key={key}>
                <td>{key}</td>
                <td>{String(value) || '—'}</td>
              </tr>
            ))}
          </tbody>
        </Table>
      </Section>

      <Section>
        <Button variant="primary" onClick={() => navigate('/updates')}>Vérifier les mises à jour</Button>
      </Section>
    </Container>
  )
}