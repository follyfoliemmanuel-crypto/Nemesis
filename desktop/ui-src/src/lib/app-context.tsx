import { createContext, useContext } from 'react'
import type { Bootstrap, PageId, ThemeMode } from '../types'

export type ToastType = 'success' | 'error' | 'info' | 'warning'

export interface AppContextValue {
  boot: Bootstrap
  refresh: () => Promise<Bootstrap | null>
  notify: (type: ToastType, message: string) => void
  navigate: (page: PageId) => void
  openConfirmations: () => void
  setTheme: (theme: ThemeMode) => Promise<void>
}

export const AppContext = createContext<AppContextValue | null>(null)

export function useApp(): AppContextValue {
  const ctx = useContext(AppContext)
  if (!ctx) {
    throw new Error('useApp doit être utilisé dans AppContext.Provider')
  }
  return ctx
}

export function errMessage(error: unknown): string {
  if (error instanceof Error) return error.message
  if (typeof error === 'string') return error
  return 'Une erreur inattendue est survenue.'
}
