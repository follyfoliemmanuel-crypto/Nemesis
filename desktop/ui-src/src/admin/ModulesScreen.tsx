import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { Alert, Badge, Button, Card, Container, Header, Main, Section, Spinner, Table } from './ui'
import { useLocation, useNavigate } from 'react-router-dom'

export function ModulesScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  [modules, setModules] = useState<any[]>([])
  [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  useEffect(() => {
    async function load() {
      try {
        const result = await run('list_modules')
        if (result.ok) setModules(result.modules || [])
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

  if (loading) return <Spinner label="Chargement des modules" />

  return (
    <Container>
      <Header>
        <h2>Modules</h2>
      </Header>

      <Section>
        <p>Note : L'application effective des modules au CORE est prévue au Lot 5.</p>
        {modules.length === 0 ? (
          <p>Aucun module chargé.</p>
        ) : (
          <Table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Nom</th>
                <th>Description</th>
                <th>Status</th>
                <th>Enabled</th>
                <th>Applied</th>
              </tr>
            </thead>
            <tbody>
              {modules.map((m: any) => (
                <tr key={m.id}>
                  <td>{m.id}</td>
                  <td>{m.name}</td>
                  <td>{m.description || '—'}</td>
                  <td>{m.status || '—'}</td>
                  <td>{String(m.enabled)}</td>
                  <td>{String(m.applied)}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>

      <Section>
        <Button variant="primary" onClick={() => navigate('/flags')}>Drapeaux</Button>
        <Button variant="primary" onClick={() => navigate('/extensions')}>Extensions</Button>
      </Section>
    </Container>
  )
}