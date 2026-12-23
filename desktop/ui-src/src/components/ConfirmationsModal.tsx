import { useEffect, useState } from 'react'
import { BellRing, CheckCircle2, ShieldAlert, X, XCircle } from 'lucide-react'
import { call } from '../lib/bridge'
import { errMessage, useApp } from '../lib/app-context'
import { formatDateTime, relativeTime } from '../lib/format'
import type { Confirmation } from '../types'
import { Alert, Badge, Button, EmptyState, Modal } from './ui'

interface Outcome {
  confirmationId: string
  title: string
  approved: boolean
  status: string
  message: string
}

export function ConfirmationsModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { boot, refresh, notify, navigate } = useApp()
  const [busy, setBusy] = useState<string | null>(null)
  const [outcome, setOutcome] = useState<Outcome | null>(null)
  const pending = boot.confirmations

  useEffect(() => {
    if (!open) setOutcome(null)
  }, [open])

  if (!open) return null

  const resolve = async (conf: Confirmation, approve: boolean) => {
    setBusy(conf.id)
    try {
      const res = await call<{
        ok: boolean
        approved: boolean
        confirmation_id: string
        execution?: { status: string; result?: Record<string, unknown> }
      }>('resolve_confirmation', conf.id, approve)
      let status = approve ? 'approved' : 'denied'
      let message = approve ? 'Action approuvée et exécutée.' : 'Action refusée : aucun fichier ni réglage n’a été modifié.'
      if (approve && res.execution) {
        status = res.execution.status || status
        const result = res.execution.result || {}
        const error = result.error || result.message
        if (status === 'completed') {
          message = typeof error === 'string' && error ? `Action exécutée : ${error}` : 'Action approuvée et exécutée avec succès.'
        } else if (status === 'pending_confirmation') {
          message = "Une nouvelle confirmation est nécessaire pour finaliser cette action."
        } else if (status === 'failed' || status === 'rejected') {
          message = String(error ?? "L'action approuvée n'a pas pu aboutir (permission refusée ou erreur).")
        } else {
          message = `Confirmation traitée (statut : ${status}).`
        }
      }
      setOutcome({ confirmationId: conf.id, title: conf.title, approved: approve, status, message })
      notify(
        approve && (status === 'completed' || status === 'approved') ? 'success' : approve ? (status === 'denied' || status === 'failed' || status === 'rejected' ? 'error' : 'info') : 'info',
        message
      )
      await refresh()
    } catch (e) {
      const msg = errMessage(e)
      notify('error', msg)
      setOutcome(null)
    } finally {
      setBusy(null)
    }
  }

  return (
    <Modal
      title={
        <span className="flex items-center gap-2">
          <BellRing size={18} style={{ color: 'var(--accent)' }} />
          Confirmations en attente
        </span>
      }
      subtitle="Les actions sensibles (déplacement, renommage, action de règle…) ne s'exécutent qu'après votre accord explicite."
      onClose={onClose}
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={() => { onClose(); navigate('permissions') }}>
            Gérer les permissions
          </Button>
          <Button variant="secondary" onClick={onClose}>
            Fermer
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {outcome && (
          <Alert
            tone={outcome.approved && (outcome.status === 'completed' || outcome.status === 'approved') ? 'success' : outcome.approved ? 'warning' : 'info'}
            title={
              outcome.approved
                ? outcome.status === 'completed' || outcome.status === 'approved'
                  ? 'Action approuvée et exécutée'
                  : 'Action approuvée'
                : 'Action refusée'
            }
            icon={outcome.approved ? CheckCircle2 : XCircle}
          >
            <div className="font-medium" style={{ color: 'var(--text-primary)' }}>{outcome.title}</div>
            <div className="mt-0.5">{outcome.message}</div>
          </Alert>
        )}

        {pending.length === 0 ? (
          <EmptyState
            icon={ShieldAlert}
            title="Aucune confirmation en attente"
            description="Tout est à jour. Lorsqu'une action demande votre accord, elle apparaîtra ici avant toute exécution."
          />
        ) : (
          <div className="space-y-3">
            {pending.map((conf) => {
              const isBusy = busy === conf.id
              const inner = (conf.payload?.payload || conf.payload?.details?.payload || {}) as Record<string, unknown>
              const summary = conf.payload?.details || {}
              return (
                <div
                  key={conf.id}
                  className="rounded-2xl p-4"
                  style={{
                    background: 'var(--bg-elevated)',
                    border: '1px solid color-mix(in srgb, var(--warning) 30%, transparent)',
                  }}
                >
                  <div className="flex flex-col md:flex-row md:items-start gap-3">
                    <span
                      className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl"
                      style={{ background: 'var(--warning-soft)', color: 'var(--warning)' }}
                    >
                      <ShieldAlert size={18} />
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-[13.5px] font-semibold" style={{ color: 'var(--text-primary)' }}>
                          {conf.title}
                        </span>
                        <Badge tone="warning">{conf.kind === 'task' ? 'Action à exécuter' : conf.kind}</Badge>
                        <Badge tone="neutral">{conf.capability}</Badge>
                        <span className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                          demandée {relativeTime(conf.created_at)}
                        </span>
                      </div>
                      <p className="text-[12.5px] mt-1.5 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                        {conf.description}
                      </p>
                      <div className="text-[11px] mt-1.5 font-mono-code" style={{ color: 'var(--text-muted)' }}>
                        {formatDateTime(conf.created_at)} · {conf.id}
                      </div>
                      {(Object.keys(inner).length > 0 || Object.keys(summary).length > 0) && (
                        <details className="mt-2.5">
                          <summary className="text-[11.5px] font-medium cursor-pointer" style={{ color: 'var(--accent)' }}>
                            Voir les détails techniques de l'action
                          </summary>
                          <pre className="code-block mt-2 max-h-48 overflow-y-auto">
                            {JSON.stringify({ details: summary, payload: inner }, null, 2)}
                          </pre>
                        </details>
                      )}
                    </div>
                    <div className="flex md:flex-col items-center gap-2 shrink-0">
                      <Button variant="primary" icon={CheckCircle2} loading={isBusy} onClick={() => void resolve(conf, true)}>
                        Approuver et exécuter
                      </Button>
                      <Button variant="danger" icon={X} loading={isBusy} onClick={() => void resolve(conf, false)}>
                        Refuser
                      </Button>
                    </div>
                  </div>
                </div>
              )
            })}
          </div>
        )}

        <Alert tone="info" title="Comment fonctionne la confirmation ?">
          Une action en attente est stockée localement et rien n'est modifié avant votre réponse. « Refuser » annule la demande sans
          toucher à vos fichiers. Vous pouvez modifier le niveau de chaque permission dans la page Permissions.
        </Alert>
      </div>
    </Modal>
  )
}
