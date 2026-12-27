import { useCallback, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { KeyRound, RefreshCw } from 'lucide-react'
import { Alert, Button, Modal, Spinner } from '../components/ui'
import { errMessage, isReauthError, useAdmin } from './context'

/** Charge des données du pont ADMIN. `load` doit être stable (useCallback ou fonction de module). */
export function useAdminData<T>(load: (run: ReturnType<typeof useAdmin>['run']) => Promise<T>) {
  const { run } = useAdmin()
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const alive = useRef(true)

  const reload = useCallback(async () => {
    setError(null)
    try {
      const value = await load(run)
      if (alive.current) setData(value)
    } catch (e) {
      if (alive.current) setError(errMessage(e))
    }
  }, [load, run])

  useEffect(() => {
    alive.current = true
    void reload()
    return () => {
      alive.current = false
    }
  }, [reload])

  return { data, setData, error, reload }
}

/** Exécute une action, affiche le résultat, et indique laquelle est en cours. */
export function useAction() {
  const { run, notify } = useAdmin()
  const [busy, setBusy] = useState<string | null>(null)
  const act = useCallback(
    async <T,>(key: string, success: string | ((result: T) => string), method: string, ...args: unknown[]): Promise<T | null> => {
      setBusy(key)
      try {
        const result = await run<T>(method, ...args)
        const message = typeof success === 'function' ? success(result) : success
        if (message) notify('success', message)
        return result
      } catch (e) {
        notify('error', errMessage(e))
        return null
      } finally {
        setBusy(null)
      }
    },
    [run, notify]
  )
  return { busy, act }
}

export function Screen({ title, subtitle, action, children }: { title: string; subtitle: string; action?: ReactNode; children: ReactNode }) {
  return (
    <div>
      <div className="page-head flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1>{title}</h1>
          <p>{subtitle}</p>
        </div>
        {action}
      </div>
      <div className="space-y-4">{children}</div>
    </div>
  )
}

export function Loading({ error, onRetry }: { error: string | null; onRetry: () => void }) {
  if (!error) return <Spinner />
  const locked = isReauthError(error)
  return (
    <div className="space-y-3">
      <Alert tone={locked ? 'info' : 'danger'} title={locked ? 'Page protégée' : 'Chargement impossible'}>
        {locked ? 'Confirme ton identité pour afficher ces informations.' : error}
      </Alert>
      <Button icon={locked ? KeyRound : RefreshCw} variant="primary" onClick={onRetry}>
        {locked ? 'Confirmer mon identité' : 'Réessayer'}
      </Button>
    </div>
  )
}

export function SecretField({
  saved,
  busy,
  placeholder,
  onSave,
  onDelete,
}: {
  saved: boolean
  busy: boolean
  placeholder: string
  onSave: (value: string) => Promise<boolean>
  onDelete: () => void
}) {
  const [value, setValue] = useState('')
  return (
    <form
      className="flex flex-wrap gap-2"
      onSubmit={async (event) => {
        event.preventDefault()
        if (value.trim() && (await onSave(value.trim()))) setValue('')
      }}
    >
      <input
        className="input flex-1 min-w-[200px]"
        type="password"
        autoComplete="off"
        value={value}
        placeholder={saved ? 'Enregistrée. Saisis-en une autre pour la remplacer' : placeholder}
        aria-label={placeholder}
        onChange={(event) => setValue(event.target.value)}
      />
      <Button type="submit" loading={busy} disabled={!value.trim()}>Enregistrer</Button>
      {saved && (
        <Button type="button" variant="danger" disabled={busy} onClick={onDelete}>Retirer</Button>
      )}
    </form>
  )
}

export function ConfirmModal({
  title,
  children,
  confirm,
  busy,
  onConfirm,
  onClose,
}: {
  title: string
  children: ReactNode
  confirm: string
  busy: boolean
  onConfirm: () => void
  onClose: () => void
}) {
  return (
    <Modal
      title={title}
      size="sm"
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Annuler</Button>
          <Button variant="danger" loading={busy} onClick={onConfirm}>{confirm}</Button>
        </>
      }
    >
      {children}
    </Modal>
  )
}
