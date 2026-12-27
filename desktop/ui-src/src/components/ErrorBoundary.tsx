import { Component } from 'react'
import type { ErrorInfo, ReactNode } from 'react'
import { AlertTriangle, RefreshCw } from 'lucide-react'
import { Button } from './ui'

export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  constructor(props: { children: ReactNode }) {
    super(props)
    this.state = { error: null }
  }

  static getDerivedStateFromError(error: Error) {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    // Journalisé uniquement côté interface ; aucune donnée n'est envoyée.
    console.error('Erreur interface NEMESIS', error, info)
  }

  render() {
    if (this.state.error) {
      return (
        <div className="h-full overflow-y-auto flex items-center justify-center p-5" style={{ background: 'var(--bg-app)' }}>
          <div className="card p-6 max-w-lg w-full">
            <div className="flex items-center gap-3 mb-3">
              <span className="flex h-10 w-10 items-center justify-center rounded-xl" style={{ background: 'var(--danger-soft)', color: 'var(--danger)' }}>
                <AlertTriangle size={19} />
              </span>
              <h1 className="text-[16px] font-bold" style={{ color: 'var(--text-primary)' }}>Une erreur d'affichage est survenue</h1>
            </div>
            <p className="text-[12.5px] mb-3" style={{ color: 'var(--text-secondary)' }}>
              Vos fichiers, règles et données locales ne sont pas affectés. Rechargez l'interface pour continuer.
            </p>
            <pre className="code-block mb-4 max-h-40 overflow-y-auto whitespace-pre-wrap">{this.state.error.message}</pre>
            <Button variant="primary" icon={RefreshCw} onClick={() => window.location.reload()}>
              Recharger l'interface
            </Button>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}
