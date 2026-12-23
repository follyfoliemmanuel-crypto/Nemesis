import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { Alert, Badge, Button, Card, Container, Header, Main, Section, Spinner, Table } from './ui'
import { useLocation, useNavigate } from 'react-router-dom'

export function AuditScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  [entries, setEntries] = useState<any[]>([])
  [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  useEffect(() => {
    async function load() {
      try {
        const result = await run('list_audit', 100)
        if (result.ok) setEntries(result.entries || [])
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

  if (loading) return <Spinner label="Chargement des journaux d'audit" />

  return (
    <Container>
      <Header>
        <h2>Journal d'audit</h2>
      </Header>

      <Section>
        <p>Les entrées d'audit enregistrent les actions administratives.</p>
        {entries.length === 0 ? (
          <p>Aucune entrée d'audit.</p>
        ) : (
          <Table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Acteur</th>
                <th>Action</th>
                <th>Cible</th>
                <th>Résultat</th>
                <th>Date</th>
              </tr>
            </thead>
            <tbody>
              {entries.map((e: any) => (
                <tr key={e.id}>
                  <td>{e.id}</td>
                  <td>{e.actor_username || '—'}</td>
                  <td>{e.action}</td>
                  <td>{e.target || '—'}</td>
                  <td>{e.result || '—'}</td>
                  <td>{e.created_at ? new Date(e.created_at).toLocaleString() : '—'}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>
    </Container>
  )
}