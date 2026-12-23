import { useEffect, useState } from 'react'
import { useAdmin } from './context'
import { Alert, Badge, Button, Card, Container, Header, Main, Section, Spinner, Table } from './ui'
import { useLocation, useNavigate } from 'react-router-dom'

const MODE_NAMES = { allowed: 'autorisée', confirm: 'confirmation demandée', denied: 'interdite' }

export function PermissionsScreen({ run, refreshSession }: { run: any; refreshSession: any }) {
  [ceilings, setCeilings] = useState<Record<string, string>>({})
  [capabilities, setCapabilities] = useState<Array<{id: string, label: string, description: string, default: string, locked: boolean}>>([])
  [loading, setLoading] = useState(true)

  useEffect(() => {
    async function load() {
      try {
        const [ceilingsResult, capsResult] = await Promise.all([
          run('get_ceilings'),
          run('get_ceilings'), // get_ceilings returns both ceilings and capabilities
        ])
        if (ceilingsResult.ok) setCeilings(ceilingsResult.ceilings || {})
        if (capsResult.ok) {
          const meta: any = {}
          // CAPABILITIES would need to be imported from the core, let's use a simplified approach
          setCapabilities((ceilingsResult.capabilities || []).map((c: any) => ({
            id: c.id,
            label: c.label,
            description: c.description,
            default: MODE_NAMES[c.default] || String(c.default),
            locked: c.locked,
          })))
        }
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

  if (loading) return <Spinner label="Chargement des permissions" />

  return (
    <Container>
      <Header>
        <h2>Permissions & plafonds</h2>
      </Header>

      <Section>
        <p>Plafonds globaux (ceiling) :</p>
        <Table>
          <thead>
            <tr>
              <th>Capacité</th>
              <th>Niveau global</th>
              <th>Verrouillé</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(ceilings).map(([cap, mode]) => (
              <tr key={cap}>
                <td>{cap}</td>
                <td>{MODE_NAMES[mode] || mode}</td>
                <td>{mode === 'denied' ? 'Oui' : 'Non'}</td>
              </tr>
            ))}
          </tbody>
        </Table>
      </Section>

      <Section>
        <p>Capabilités disponibles :</p>
        {capabilities.length > 0 ? (
          <Table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Libellé</th>
                <th>Par défaut</th>
                <th>Verrouillé</th>
              </tr>
            </thead>
            <tbody>
              {capabilities.map((c: any) => (
                <tr key={c.id}>
                  <td>{c.id}</td>
                  <td>{c.label}</td>
                  <td>{c.default}</td>
                  <td>{String(c.locked)}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        ) : (
          <p>Aucune capacité chargée.</p>
        )}
      </Section>
    </Container>
  )
}