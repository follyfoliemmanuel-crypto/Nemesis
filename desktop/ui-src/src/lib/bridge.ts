export interface PyWebViewApi {
  [method: string]: (...args: unknown[]) => Promise<unknown>
}

declare global {
  interface Window {
    pywebview?: { api: PyWebViewApi }
  }
}

export function bridgeAvailable(): boolean {
  // pywebview pose d'abord un objet vide, puis ses méthodes : sur un PC chargé, l'écart suffit à afficher une erreur.
  return Object.keys(window.pywebview?.api ?? {}).length > 0
}

export async function waitForBridge(timeoutMs = 9000): Promise<boolean> {
  if (bridgeAvailable()) return true
  return new Promise((resolve) => {
    let settled = false
    const finish = (value: boolean) => {
      if (settled) return
      settled = true
      window.removeEventListener('pywebviewready', onReady)
      resolve(value)
    }
    const onReady = () => finish(bridgeAvailable())
    window.addEventListener('pywebviewready', onReady)
    const started = Date.now()
    const timer = window.setInterval(() => {
      if (bridgeAvailable()) {
        window.clearInterval(timer)
        finish(true)
      } else if (Date.now() - started > timeoutMs) {
        window.clearInterval(timer)
        finish(false)
      }
    }, 120)
  })
}

function cleanError(raw: unknown): string {
  let text = ''
  if (typeof raw === 'string') text = raw
  else if (raw && typeof raw === 'object' && 'message' in raw) text = String((raw as { message: unknown }).message)
  else text = String(raw ?? 'Erreur inconnue')
  // Les erreurs pywebview contiennent parfois une trace Python : on garde le message utile.
  const lines = text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
  const last = lines.length ? lines[lines.length - 1] : text
  return last.replace(/^[A-Za-z_.]*Error:\s*/, '').replace(/^ValueError:\s*/, '')
}

export async function call<T = unknown>(method: string, ...args: unknown[]): Promise<T> {
  const ready = await waitForBridge()
  const api = window.pywebview?.api
  if (!ready || !api) {
    throw new Error(
      "Interface Desktop non connectée. Lance NEMESIS avec « python -m nemesis » (ou l'installateur Windows)."
    )
  }
  const fn = api[method]
  if (typeof fn !== 'function') {
    throw new Error(`Méthode du noyau indisponible : ${method}`)
  }
  try {
    return (await fn(...args)) as T
  } catch (raw) {
    throw new Error(cleanError(raw))
  }
}
