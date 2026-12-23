import { useCallback, useState } from 'react'
import { call } from './bridge'
import { errMessage, useApp } from './app-context'

interface RunOptions<T> {
  success?: string | ((result: T) => string | null)
  onDone?: (result: T) => void
  silentPending?: boolean
}

type TaskLike = {
  status?: string
  result?: { error?: string; message?: string } & Record<string, unknown>
}

export function useTask() {
  const { notify, refresh, openConfirmations } = useApp()
  const [busy, setBusy] = useState<string | null>(null)

  const run = useCallback(
    async <T,>(key: string, fn: () => Promise<T>, opts: RunOptions<T> = {}): Promise<T | null> => {
      if (busy) {
        notify('info', 'Une opération est déjà en cours.')
        return null
      }
      setBusy(key)
      try {
        const res = await fn()
        const task = res as unknown as TaskLike
        const isTask = Boolean(task && typeof task === 'object' && typeof task.status === 'string')
        if (isTask && task.status === 'pending_confirmation') {
          if (!opts.silentPending) {
            notify('info', "Confirmation requise : vérifiez la demande avant d'autoriser l'action.")
          }
          await refresh()
          openConfirmations()
        } else if (isTask && (task.status === 'failed' || task.status === 'rejected')) {
          const msg = task.result?.error || task.result?.message || "L'opération a échoué."
          notify('error', msg)
        } else if (opts.success) {
          const msg = typeof opts.success === 'function' ? opts.success(res) : opts.success
          if (msg) notify('success', msg)
        }
        await refresh()
        opts.onDone?.(res)
        return res
      } catch (error) {
        notify('error', errMessage(error))
        return null
      } finally {
        setBusy(null)
      }
    },
    [busy, notify, openConfirmations, refresh]
  )

  return { busy, run }
}

export function usePickFolder() {
  const { notify } = useApp()
  return useCallback(async (): Promise<string | null> => {
    try {
      const result = await call<string | null>('pick_folder')
      return result || null
    } catch (error) {
      notify('error', errMessage(error))
      return null
    }
  }, [notify])
}

export function usePickFile() {
  const { notify } = useApp()
  return useCallback(async (): Promise<string | null> => {
    try {
      const result = await call<string | null>('pick_file')
      return result || null
    } catch (error) {
      notify('error', errMessage(error))
      return null
    }
  }, [notify])
}
