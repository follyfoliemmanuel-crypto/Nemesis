import { createContext, useContext } from 'react'
import type { AdminSession, AdminUser, RuntimeInfo, SessionStatus } from './types'

export type ToastType = 'success' | 'error' | 'info' | 'warning'

export interface AdminContextValue {
  runtime: RuntimeInfo
  user: AdminUser
  session: AdminSession | null
  sessionStatus: SessionStatus
  reauthWindowSeconds: number
  /** Appelle une méthode du pont ADMIN ; gère automatiquement la ré-authentification. */
  run: <T = unknown>(method: string, ...args: unknown[]) => Promise<T>
  notify: (type: ToastType, message: string) => void
  refreshSession: () => Promise<SessionStatus | null>
  openReauth: () => void
  openChangePassword: () => void
  navigate: (page: string) => void
  lock: () => Promise<void>
  logout: () => Promise<void>
}

export const AdminContext = createContext<AdminContextValue | null>(null)

export function useAdmin(): AdminContextValue {
  const ctx = useContext(AdminContext)
  if (!ctx) throw new Error('useAdmin doit être utilisé dans AdminContext.Provider')
  return ctx
}

export function errMessage(error: unknown): string {
  if (error instanceof Error) return error.message
  if (typeof error === 'string') return error
  return 'Une erreur inattendue est survenue.'
}

export function isReauthError(message: string): boolean {
  return /réauthentification requise/i.test(message)
}

export function isAuthError(message: string): boolean {
  return /authentification .*requise/i.test(message) || /session expirée/i.test(message)
}

export function formatUnix(seconds: number | null | undefined): string {
  if (!seconds) return '—'
  try {
    return new Date(seconds * 1000).toLocaleString('fr-FR')
  } catch {
    return '—'
  }
}
