import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { Alert, Badge, Button, Card, Container, Header, Main, Section, Spinner, Table } from './ui'
import { useLocation, useNavigate } from 'react-router-dom'

export function SecretsScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  [secrets, setSecrets] = useState<any[]>([])
  [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  useEffect(() => {
    async function load() {
      try {
        const result = await run('list_secrets')
        if (result.ok) setSecrets(result.secrets || [])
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

  if (loading) return <Spinner label="Chargement des secrets" />

  return (
    <Container>
      <Header>
        <h2>Secrets (écriture seule)</h2>
      </Header>

      <Section>
        <p className="hint">Les valeurs de secret ne sont jamais affichées. Seules les noms et catégories sont visibles.</p>
        {secrets.length === 0 ? (
          <p>Aucun secret enregistré.</p>
        ) : (
          <Table>
            <thead>
              <tr>
                <th>Nom</th>
                <th>Catégorie</th>
                <th>Valeur</th>
              </tr>
            </thead>
            <tbody>
              {secrets.map((s: any) => (
                <tr key={s.name}>
                  <td>{s.name}</td>
                  <td>{s.category}</td>
                  <td>{String(s.has_value)}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>

      <Section>
        <p><strong>Préfixes réservés (gérés par des modules dédiés) :</strong> {result?.reserved_prefixes?.join(', ') || '—'}</p>
        <p><strong>Note :</strong> {result?.note || '—'}</p>
      </Section>
    </Container>
  )
}