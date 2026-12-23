import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { Alert, Badge, Button, Card, Container, Header, Main, Section, Spinner } from './ui'
import { useLocation, useNavigate } from 'react-router-dom'

export function TechnicalLogsScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  [logs, setLogs] = useState<any[]>([])
  [loading, setLoading] = useState(true)
  const navigate = useNavigate()
  const [source, setSource] = useState<'core' | 'profiles'>('core')

  useEffect(() => {
    async function load() {
      try {
        const result = await run('list_technical_logs', 200, source)
        if (result.ok) setLogs(result.files || [])
      } catch (e: any) {
        notify('error', errMessage(e))
      } finally {
        setLoading(false)
      }
    }
    load()
    const id = setInterval(load, 15000)
    return () => clearInterval(id)
  }, [run, source])

  if (loading) return <Spinner label="Chargement des journaux techniques" />

  return (
    <Container>
      <Header>
        <h2>Journaux techniques</h2>
      </Header>

      <Section>
        <p>Source : {source === 'core' ? 'CORE (local)' : 'Profils (locaux)'}</p>
        {logs.length === 0 ? (
          <p>Aucun journal technique.</p>
        ) : (
          <div>
            <p>Fichiers : {logs.length}</p>
            <Button variant="secondary" onClick={() => setSource(source === 'core' ? 'profiles' : 'core')}>
              {source === 'core' ? 'Voir les journaux de profils' : 'Voir les journaux CORE'}
            </Button>
          </div>
        )}
      </Section>
    </Container>
  )
}