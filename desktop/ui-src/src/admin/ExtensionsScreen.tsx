import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { Alert, Badge, Button, Card, Container, Header, Main, Section, Spinner, Table } from './ui'
import { useLocation, useNavigate } from 'react-router-dom'

export function ExtensionsScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  [extensions, setExtensions] = useState<any[]>([])
  [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  useEffect(() => {
    async function load() {
      try {
        const result = await run('list_extensions')
        if (result.ok) setExtensions(result.extensions || [])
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

  if (loading) return <Spinner label="Chargement des extensions" />

  return (
    <Container>
      <Header>
        <h2>Extensions</h2>
      </Header>

      <Section>
        <p>Les extensions étendent les fonctionnalités de NEMESIS.</p>
        {extensions.length === 0 ? (
          <p>Aucune extension enregistrée.</p>
        ) : (
          <Table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Nom</th>
                <th>Version</th>
                <th>Description</th>
                <th>Enabled</th>
              </tr>
            </thead>
            <tbody>
              {extensions.map((e: any) => (
                <tr key={e.id}>
                  <td>{e.id}</td>
                  <td>{e.name}</td>
                  <td>{e.version || '—'}</td>
                  <td>{e.description || '—'}</td>
                  <td>{String(e.enabled)}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>

      <Section>
        <Button variant="primary" onClick={() => navigate('/modules')}>Modules</Button>
      </Section>
    </Container>
  )
}