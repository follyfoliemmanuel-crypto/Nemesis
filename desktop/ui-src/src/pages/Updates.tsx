import { useEffect, useState } from "react"
import { useApp } from "../lib/app-context"
import { Badge, Button, Card, CardTitle, Field, Toggle } from "../components/ui"
import { useLocation, useNavigate } from "react-router-dom"

const UPDATE_API = "https://nemesis-api.ne.mes/api/updates/check"

export function UpdatesPage() {
  const { refresh, notify } = useApp()
  const [updating, setUpdating] = useState(false)
  const [updateInfo, setUpdateInfo] = useState<{
    current: string
    latest?: string
    severity?: string
    changelog?: string
    releaseDate?: string
    forced?: boolean
  } | null>(null)
  const [checking, setChecking] = useState(false)
  const [deferred, setDeferred] = useState(false)
  const navigate = useNavigate()
  const location = useLocation()

  // Vérification au montage
  useEffect(() => {
    async function checkUpdate() {
      setChecking(true)
      try {
        const result = await fetch(UPDATE_API, {
          method: "GET",
          headers: {
            "User-Agent": "Nemesis/1.1.0",
            "Accept": "application/json",
          },
        })

        if (!result.ok) {
          setUpdateInfo(null)
          setChecking(false)
          return
        }

        const data = await result.json()
        setUpdateInfo({
          current: data.current_version || "1.1.0",
          latest: data.latest_version,
          severity: data.severity,
          changelog: data.changelog,
          releaseDate: data.release_date,
          forced: data.forced || false,
        })

        // Notification si nouvelle version
        if (data.latest_version && isVersionGreater(data.latest_version, data.current_version)) {
          notify({
            type: "info",
            title: "Mise à jour disponible",
            message: `Version ${data.latest_version} est disponible.`,
            duration: 8000,
          })
        }

        setChecking(false)
      } catch (error) {
        setUpdateInfo(null)
        setChecking(false)
      }
    }

    checkUpdate()
    const interval = setInterval(checkUpdate, 24 * 60 * 60 * 1000)
    return () => clearInterval(interval)
  }, [refresh, notify])

  // Comparaison de version
  function isVersionGreater(a: string, b: string): boolean {
    const parse = (v: string) =>
      v.split(".").map((part) => parseInt(part, 10) || 0)
    const pa = parse(a)
    const pb = parse(b)
    for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
      if (pa[i] > pb[i]) return true
      if (pa[i] < pb[i]) return false
    }
    return false
  }

  if (checking) {
    return (
      <div className="p-6 bg-[var(--bg-elevated)] rounded-lg">
        <p className="text-[12px] text-[var(--text-secondary)]">
          Vérification en cours...
        </p>
      </div>
    )
  }

  if (!updateInfo) {
    return (
      <div className="p-6 bg-[var(--bg-elevated)] rounded-lg">
        <p className="text-[12px] text-[var(--text-secondary)]">
          Aucune information de mise à jour chargée. Vérifiez votre connexion.
        </p>
      </div>
    )
  }

  return (
    <div className="p-6 bg-[var(--bg-elevated)] rounded-lg">
      <Card>
        <CardTitle title="Mises à jour" subtitle="Vérification de la version disponible" icon={Rocket} />
        {updateInfo.current && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
            <div>
              <p className="text-[10px] text-[var(--text-secondary)] uppercase tracking-wider">Version installée</p>
              <p className="text-[14px] font-medium" style={{ color: "var(--text-primary)" }}>
                {updateInfo.current}
              </p>
            </div>
            {updateInfo.latest && (
              <div>
                <p className="text-[10px] text-[var(--text-secondary)] uppercase tracking-wider">Nouvelle version</p>
                <p className="text-[14px] font-medium" style={{ color: "var(--success)" }}>
                  {updateInfo.latest}
                </p>
              </div>
            )}
          </div>
        )}

        {updateInfo.latest && updateInfo.severity && (
          <Badge tone={updateInfo.severity === "critical" ? "danger" : updateInfo.severity === "security" ? "warning" : "success"}>
            {updateInfo.severity}
          </Badge>
        )}

        {updateInfo.changelog && (
          <div className="mt-4 text-sm text-[var(--text-secondary)] line-clamp-4">
            <strong>Nouveautés :</strong>
            <p>{updateInfo.changelog}</p>
          </div>
        )}

        {updateInfo.releaseDate && (
          <div className="mt-2 text-xs text-[var(--text-secondary)]">
            Publiée le {new Date(updateInfo.releaseDate).toLocaleDateString()}
          </div>
        )}

        {updateInfo.forced && (
          <Alert tone="danger" title="⚠ Mise à jour obligatoire">
            Cette mise à jour est marquée comme obligatoire. Elle sera installée au prochain redémarrage.
          </Alert>
        )}

        {updateInfo.latest && (
          <div className="mt-6">
            <Button variant="primary" onClick={() => window.open(`https://nemesis.io/download/${updateInfo.latest}`, "_blank")}>
              Télécharger la mise à jour
            </Button>
            <Button variant="ghost" onClick={() => setDeferred(true)}>Reporter</Button>
          </div>
        )}

        {setDeferred && (
          <div className="mt-4 text-sm text-[var(--text-secondary)]">
            La mise à jour sera vérifiée au prochain démarrage.
          </div>
        )}
      </Card>
    </div>
  )
}