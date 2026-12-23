import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { Alert, Badge, Button, Card, Container, Header, Main, Section, Spinner, Table } from './ui'
import { useLocation, useNavigate } from 'react-router-dom'

export function FlagsScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  [flags, setFlags] = useState<Record<string, boolean>>({})
  [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  useEffect(() => {
    async function load() {
      try {
        const result = await run('list_flags')
        if (result.ok) setFlags(result.flags || {})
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

  if (loading) return <Spinner label="Chargement des drapeaux" />

  return (
    <Container>
      <Header>
        <h2>Drapeaux de fonctionnalités</h2>
      </Header>

      <Section>
        <p>Les drapeaux permettent d'activer/désactiver des fonctionnalités expérimentales.</p>
        {Object.keys(flags).length === 0 ? (
          <p>Aucun drapeau chargé.</p>
        ) : (
          <Table>
            <thead>
              <tr>
                <th>Drapeau</th>
                <th>Activé</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(flags).map(([name, enabled]) => (
                <tr key={name}>
                  <td>{name}</td>
                  <td>
                    <Button
                      variant={enabled ? 'secondary' : 'ghost'}
                      size="sm"
                      onClick={() => run('set_flag', name, !enabled)}
                    >
                      {enabled ? 'Désactiver' : 'Activer'}
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>
    </Container>
  )
}