import { useEffect, useState } from "react"
import { useApp } from "../lib/app-context"
import { Badge, Button } from "./ui"
import { cn } from "../lib/cn"

const UPDATE_API = "https://nemesis-api.ne.mes/api/updates/check"

export function UpdateBadge() {
  const { refresh, notify } = useApp()
  const [hasUpdate, setHasUpdate] = useState<boolean | null>(null)
  const [isChecking, setIsChecking] = useState(false)

  useEffect(() => {
    async function checkUpdate() {
      setIsChecking(true)
      try {
        const result = await fetch(UPDATE_API, {
          method: "GET",
          headers: {
            "User-Agent": "Nemesis/1.1.0",
            "Accept": "application/json",
          },
        })

        if (!result.ok) {
          setHasUpdate(null)
          return
        }

        const data = await result.json()

        // Logique de comparaison de version
        const current = data.current_version || "1.1.0"
        const latest = data.latest_version

        if (latest && isVersionGreater(latest, current)) {
          setHasUpdate(true)
          notify({
            type: "success",
            title: "Nouvelle version disponible",
            message: `Version ${latest} est disponible.`,
            duration: 10000,
          })
        } else {
          setHasUpdate(false)
        }
      } catch (error) {
        // Erreur silencieuse - pas de notification en cas d'échec réseau
        setHasUpdate(null)
      } finally {
        setIsChecking(false)
      }
    }

    checkUpdate()

    // Vérification périodique toutes les 24h
    const interval = setInterval(checkUpdate, 24 * 60 * 60 * 1000)
    return () => clearInterval(interval)
  }, [refresh])

  return (
    <Badge
      tone={hasUpdate === true ? "success" : hasUpdate === false ? "neutral" : "info"}
      className="update-badge"
      title={hasUpdate === true ? "Mise à jour disponible" : hasUpdate === false ? "À jour" : "Vérification en cours"}
    >
      {hasUpdate === true && (
        <span className="update-badge-dot" />
      )}
      {hasUpdate !== false && <svg
        xmlns="http://www.w3.org/2000/svg"
        width="12"
        height="12"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        className="update-badge-svg"
      >
        <path d="M12 2v4l2 2L10 16l-2-2L12 10l2-2zm0 8v4l2 2L10 20l-2-2L12 14l2-2zm0-4v4l2-2H3v-4h7.59l1.41 1.41l-2.3 2.3zm11.44 11.44l-2.3-2.3L18 15l2.29 2.29l2.12-2.12zm-2.18 2.18l2.29 2.29L21 18l-2.12 2.12zm1.55-4.18l-1.41-1.41L18 15l1.75 1.75zm-10.3-2.12l2.12-2.12L15 21l-2.12-2.12zm3.09 1.45l1.41 1.41l-2.12 2.12zm10.3 0l1.41-1.41L15 18l-1.75 1.75zm8.12 7.74l1.41 1.41l-2.12-2.12zm-7.78-6.27l-1.41-1.41l2.12 2.12zm10.74 9.63l1.41-1.41l2.12 2.12zm3.98-3.98l1.41-1.41l2.12 2.12zm1.56 9.41l1.41 1.41l2.12-2.12zm-8.76 1.56l-1.41 1.41l2.12-2.12zm7.72 5.16l1.41 1.41l2.12-2.12zm-6.18 9.61l-1.41 1.41l2.12 2.12zm1.56-9.41l-1.41 1.41l2.12 2.12z" />
      </svg>}
      {hasUpdate === null && (
        <svg
          xmlns="http://www.w3.org/2000/svg"
          width="12"
          height="12"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
        >
          <circle cx="12" cy="12" r="10" />
          <path d="M12 2v4l2 2L10 16l-2-2L12 10l2-2zm0 8v4l2 2L10 20l-2-2L12 14l2-2" />
        </svg>
      )}
    </Badge>
  )
}

function isVersionGreater(a: string, b: string): boolean {
  const parse = (v: string) =>
    v
      .split(".")
      .map((part) => parseInt(part, 10) || 0)
  const pa = parse(a)
  const pb = parse(b)
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
    if (pa[i] > pb[i]) return true
    if (pa[i] < pb[i]) return false
  }
  return false
}