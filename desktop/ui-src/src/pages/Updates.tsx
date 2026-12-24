import { useEffect, useState } from "react"
import { useApp } from "../lib/app-context"
import { Rocket } from "lucide-react"
import { useLocation, useNavigate } from "react-router-dom"
import { cn } from "../lib/cn"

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
          notify('info', 'Mise à jour disponible: Version ' + data.latest_version + ' est disponible.')
        }

        setChecking(false)
      } catch (error) {
        setUpdateInfo(null)
        setChecking(false)
      }
    }

    checkUpdate()
    const interval = setInterval(checkUpdate, 24 * 60 * 1000)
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
        <p className="text-[12px] text-[var(--text-secondary)]">Vérification en cours...</p>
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
    <div className="bg-[var(--bg-elevated)] rounded-lg p-6">
      <h2 className="text-xl font-bold mb-4">Mises à jour</h2>
      <div className="flex items-center gap-3 mb-4">
        <Rocket className="h-5 w-5" />
        <span>Mises à jour</span>
      </div>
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
        <span className="inline-flex items-center gap-2 rounded bg-[var(--accent-soft)] px-2.5 py-0.5 text-sm">
          {updateInfo.severity}
        </span>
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
        <div className="mt-4 rounded-2xl p-4 bg-[var(--bg-surface)] border border-[var(--border-subtle)]">
          <p className="text-[12px] text-[var(--error)]">
            ⚠ Mise à jour obligatoire
            Cette mise à jour est marquée comme obligatoire. Elle sera installée au prochain redémarrage.
          </p>
        </div>
      )}

      {updateInfo.latest && (
        <div className="mt-6">
          <button className="btn btn-primary" onClick={() => window.open("https://nemesis.io/download/" + updateInfo.latest, "_blank")}>
            Télécharger la mise à jour
          </button>
          <button className="btn ghost" onClick={() => setDeferred(true)}>Reporter</button>
        </div>
      )}

      {deferred && (
        <div className="mt-4 text-sm text-[var(--text-secondary)]">
          La mise à jour sera vérifiée au prochain démarrage.
        </div>
      )}
    </div>
  )
}