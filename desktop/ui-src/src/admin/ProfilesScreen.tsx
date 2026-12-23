import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { Alert, Badge, Button, Card, Container, Header, Main, Section, Spinner, Table } from './ui'
import { useLocation, useNavigate } from 'react-router-dom'

export function ProfilesScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  [profiles, setProfiles] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  useEffect(() => {
    async function load() {
      try {
        const result = await run('list_profiles')
        if (result.ok) setProfiles(result.profiles || [])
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

  if (loading) return <Spinner label="Chargement des profils" />

  return (
    <Container>
      <Header>
        <h2>Profils locaux</h2>
      </Header>

      <Section>
        {profiles.length === 0 ? (
          <p>Aucun profil local créé.</p>
        ) : (
          <Table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Nom</th>
                <th>Par défaut</th>
                <th>Base de données</th>
                <th>Taille</th>
              </tr>
            </thead>
            <tbody>
              {profiles.map((p: any) => (
                <tr key={p.id}>
                  <td>{p.id}</td>
                  <td>{p.display_name || p.id}</td>
                  <td>{String(p.default)}</td>
                  <td>{String(p.db_exists)}</td>
                  <td>{p.db_size_bytes > 0 ? (p.db_size_bytes / 1024).toFixed(1) + ' Ko' : '—'}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>
    </Container>
  )
}