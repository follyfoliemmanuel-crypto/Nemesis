import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { Alert, Badge, Button, Card, Container, Header, Main, Section, Spinner, Table } from './ui'
import { useLocation, useNavigate } from 'react-router-dom'

export function DatabaseScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  [status, setStatus] = useState<any>(null)
  [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  useEffect(() => {
    async function load() {
      try {
        const result = await run('database_status')
        setStatus(result.ok ? result : null)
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

  if (loading) return <Spinner label="Chargement de la base de données" />

  if (!status) return <Alert tone="error" title="Impossible de charger l'état de la base de données" />

  return (
    <Container>
      <Header>
        <h2>Base de données</h2>
      </Header>

      <Section>
        <p>Base core : {String(status.core?.exists ? 'existe' : 'absente')}</p>
        <p>Taille core : {status.core?.size_bytes > 0 ? (status.core.size_bytes / 1024 / 1024).toFixed(2) + ' Mo' : '—'}</p>
        <p>Intégrité core : {String(status.core?.integrity?.ok ? 'ok' : status.core?.integrity?.result || '—')}</p>
      </Section>

      <Section>
        <p>Profils : {String(status.profiles?.length || 0)}</p>
        {status.profiles?.map((p: any) => (
          <div key={p.profile_id} style={{ marginBottom: '8px', padding: '6px', border: '1px solid var(--border-subtle)', borderRadius: '4px' }}>
            <strong>{p.profile_id}</strong> : {String(p.exists ? 'existe' : 'absente')}<br/>
            Taille : {p.size_bytes > 0 ? (p.size_bytes / 1024).toFixed(1) + ' Ko' : '—'}<br/>
            Intégrité : {String(p.integrity?.ok ? 'ok' : p.integrity?.result || '—')}
          </div>
        ))}
      </Section>

      <Section>
        <Button variant="primary" onClick={() => navigate('/database/tables')}>Tables</Button>
        <Button variant="primary" onClick={() => navigate('/database/rows')}>Lignes</Button>
        <Button variant="primary" onClick={() => navigate('/database/integrity')}>Vérification d'intégrité</Button>
        <Button variant="primary" onClick={() => navigate('/database/backup')}>Sauvegarde</Button>
        <Button variant="primary" onClick={() => navigate('/database/vacuum')}>Vacuum</Button>
      </Section>
    </Container>
  )
}