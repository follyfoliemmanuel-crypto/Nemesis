import { useState } from 'react'
import {
  BellRing,
  CheckCircle2,
  FolderPlus,
  Globe,
  History,
  Lock,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  X,
  XCircle,
} from 'lucide-react'
import { call } from '../lib/bridge'
import { errMessage, useApp } from '../lib/app-context'
import { usePickFolder } from '../lib/actions'
import { formatDateTime, relativeTime } from '../lib/format'
import type { Confirmation, PermissionMode, PermissionRow } from '../types'
import { Alert, Badge, Button, Card, CardTitle, EmptyState, IconButton } from '../components/ui'

const MODE_ORDER: PermissionMode[] = ['allowed', 'confirm', 'denied']

const MODE_LABELS: Record<PermissionMode, string> = {
  allowed: 'Autorisé',
  confirm: 'Confirmer',
  denied: 'Refusé',
}

const MODE_TONES: Record<PermissionMode, 'success' | 'warning' | 'danger'> = {
  allowed: 'success',
  confirm: 'warning',
  denied: 'danger',
}

function capabilityIcon(cap: string) {
  if (cap.startsWith('files.')) return ShieldCheck
  if (cap === 'network.access') return Globe
  if (cap === 'ai.external') return Sparkles
  if (cap === 'programs.execute') return ShieldAlert
  return Lock
}

export function PermissionsPage() {
  const { boot, refresh, notify, openConfirmations } = useApp()
  const pickFolder = usePickFolder()
  const [busy, setBusy] = useState<string | null>(null)
  const permissions = boot.permissions
  const pending = boot.confirmations
  const events = boot.activity.permission_events
  const counts = {
    allowed: permissions.filter((p) => p.effective_mode === 'allowed').length,
    confirm: permissions.filter((p) => p.effective_mode === 'confirm').length,
    denied: permissions.filter((p) => p.effective_mode === 'denied').length,
  }
  const fileCaps = permissions.filter((p) => p.capability.startsWith('files.'))
  const systemCaps = permissions.filter((p) => !p.capability.startsWith('files.'))

  const changePermission = async (cap: string, mode: PermissionMode, scopes: string[]) => {
    setBusy(cap)
    try {
      await call('set_permission', cap, mode, scopes)
      notify('success', `« ${permissions.find((p) => p.capability === cap)?.label ?? cap} » : ${MODE_LABELS[mode].toLowerCase()}.`)
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const addScope = async (perm: PermissionRow) => {
    const folder = await pickFolder()
    if (!folder) return
    if (perm.scopes.includes(folder)) {
      notify('info', 'Ce dossier est déjà autorisé.')
      return
    }
    await changePermission(perm.capability, perm.mode, [...perm.scopes, folder])
  }

  const removeScope = async (perm: PermissionRow, scope: string) => {
    await changePermission(perm.capability, perm.mode, perm.scopes.filter((s) => s !== scope))
  }

  const resolve = async (conf: Confirmation, approve: boolean) => {
    setBusy(conf.id)
    try {
      const outcome = await call<{ approved: boolean; execution?: { status: string; result?: Record<string, unknown> } }>(
        'resolve_confirmation',
        conf.id,
        approve
      )
      if (approve && outcome.execution) {
        const execStatus = outcome.execution.status
        const error = outcome.execution.result?.error
        if (execStatus === 'completed') {
          notify('success', `Action approuvée et exécutée : ${conf.title.replace(/^Confirmer\s*:\s*/i, '')}.`)
        } else if (execStatus === 'failed' || execStatus === 'rejected') {
          notify('error', String(error ?? "L'action approuvée n'a pas pu aboutir."))
        } else {
          notify('info', `Confirmation traitée (${execStatus}).`)
        }
      } else {
        notify(approve ? 'success' : 'info', approve ? 'Action approuvée.' : 'Action refusée : rien n’a été modifié.')
      }
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const renderRow = (perm: PermissionRow) => {
    const locked = !perm.implemented
    const Icon = capabilityIcon(perm.capability)
    const supportsScopes = perm.capability === 'files.move' || perm.scopes.length > 0
    const isBusy = busy === perm.capability
    return (
      <div
        key={perm.capability}
        className="rounded-2xl p-4"
        style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}
      >
        <div className="flex flex-col lg:flex-row lg:items-start gap-3">
          <div className="flex items-start gap-3 flex-1 min-w-0">
            <span
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl"
              style={{
                background: perm.effective_mode === 'denied' ? 'var(--danger-soft)' : perm.effective_mode === 'confirm' ? 'var(--warning-soft)' : 'var(--success-soft)',
                color: perm.effective_mode === 'denied' ? 'var(--danger)' : perm.effective_mode === 'confirm' ? 'var(--warning)' : 'var(--success)',
              }}
            >
              <Icon size={17} />
            </span>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[13.5px] font-semibold" style={{ color: 'var(--text-primary)' }}>{perm.label}</span>
                {locked && <Badge tone="danger" icon={Lock}>Toujours refusé</Badge>}
                {perm.ceiling && !locked && (
                  <Badge tone="warning" icon={Lock}>
                    Limité par l'administrateur : {MODE_LABELS[perm.ceiling].toLowerCase()}
                  </Badge>
                )}
                {perm.mode !== perm.default && !locked && <Badge tone="violet">Modifié</Badge>}
              </div>
              <p className="text-[12px] mt-1 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>{perm.description}</p>
              {supportsScopes && (
                <div className="mt-2.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wide mb-1.5" style={{ color: 'var(--text-muted)' }}>
                    Autres dossiers autorisés
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {perm.scopes.length === 0 && (
                      <span className="text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
                        Aucun — seuls les dossiers surveillés sont autorisés.
                      </span>
                    )}
                    {perm.scopes.map((scope) => (
                      <span
                        key={scope}
                        className="inline-flex items-center gap-1.5 rounded-lg pl-2.5 pr-1 py-1 text-[11px] font-mono-code max-w-full"
                        style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)', color: 'var(--text-secondary)' }}
                        title={scope}
                      >
                        <span className="truncate max-w-[240px]">{scope}</span>
                        <button
                          type="button"
                          title="Retirer ce dossier"
                          onClick={() => void removeScope(perm, scope)}
                          disabled={isBusy}
                          style={{ background: 'none', border: 'none', color: 'var(--text-muted)', cursor: 'pointer', padding: 2, display: 'inline-flex' }}
                        >
                          <X size={12} />
                        </button>
                      </span>
                    ))}
                    <Button size="sm" variant="ghost" icon={FolderPlus} disabled={isBusy} onClick={() => void addScope(perm)}>
                      Ajouter un dossier
                    </Button>
                  </div>
                </div>
              )}
            </div>
          </div>
          <div className="flex items-center gap-1 p-1 rounded-xl shrink-0 self-start" style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)' }}>
            {(['allowed', 'confirm', 'denied'] as PermissionMode[]).map((mode) => {
              const active = perm.effective_mode === mode
              const overLimit = perm.ceiling !== null && MODE_ORDER.indexOf(mode) < MODE_ORDER.indexOf(perm.ceiling)
              const noQuestion = perm.on_off && mode === 'confirm'
              const disabled = isBusy || overLimit || noQuestion || (locked && mode !== 'denied')
              const tone = MODE_TONES[mode]
              return (
                <button
                  key={mode}
                  type="button"
                  disabled={disabled}
                  title={
                    locked && mode !== 'denied'
                      ? 'NEMESIS ne sait pas faire cette action. Elle reste refusée pour ta sécurité.'
                      : noQuestion
                        ? 'Ici, c’est oui ou non : NEMESIS n’a pas de moment où te poser la question.'
                      : overLimit
                        ? "L'administrateur de ce PC ne permet pas ce choix."
                        : undefined
                  }
                  onClick={() => { if (!active) void changePermission(perm.capability, mode, perm.scopes) }}
                  className="rounded-[var(--radius-control)] px-3 py-1.5 text-[12px] font-semibold transition-all"
                  style={{
                    background: active
                      ? tone === 'success'
                        ? 'var(--success-soft)'
                        : tone === 'warning'
                          ? 'var(--warning-soft)'
                          : 'var(--danger-soft)'
                      : 'transparent',
                    color: active
                      ? tone === 'success'
                        ? 'var(--success)'
                        : tone === 'warning'
                          ? 'var(--warning)'
                          : 'var(--danger)'
                      : 'var(--text-secondary)',
                    border: active ? `1px solid color-mix(in srgb, var(--${tone}) 35%, transparent)` : '1px solid transparent',
                    opacity: disabled && !active ? 0.4 : 1,
                    cursor: disabled ? 'not-allowed' : 'pointer',
                  }}
                >
                  {MODE_LABELS[mode]}
                </button>
              )
            })}
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {(
          [
            ['allowed', counts.allowed, 'Autorisées', CheckCircle2],
            ['confirm', counts.confirm, 'Avec confirmation', BellRing],
            ['denied', counts.denied, 'Refusées', XCircle],
          ] as Array<[PermissionMode, number, string, typeof CheckCircle2]>
        ).map(([mode, count, label, Icon]) => (
          <Card key={mode}>
            <div className="flex items-center gap-3">
              <span
                className="flex h-10 w-10 items-center justify-center rounded-xl"
                style={{
                  background: mode === 'allowed' ? 'var(--success-soft)' : mode === 'confirm' ? 'var(--warning-soft)' : 'var(--danger-soft)',
                  color: mode === 'allowed' ? 'var(--success)' : mode === 'confirm' ? 'var(--warning)' : 'var(--danger)',
                }}
              >
                <Icon size={19} />
              </span>
              <div>
                <div className="text-[11.5px] uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>{label}</div>
                <div className="text-[22px] font-bold leading-tight" style={{ color: 'var(--text-primary)' }}>{count}</div>
              </div>
            </div>
          </Card>
        ))}
      </div>

      <Alert tone="info" title="Le mode le plus restrictif l'emporte toujours">
        Une limite fixée par l'administrateur s'applique toujours, même à une règle automatique. Une règle « automatique » que tu
        crées se passe de ta confirmation, mais jamais d'un refus. La suppression définitive de fichiers
        et l'exécution de programmes restent interdites, même si tu modifies les autres réglages.
      </Alert>

      {pending.length > 0 && (
        <Card>
          <CardTitle
            title="Confirmations en attente"
            subtitle="Ces actions sensibles ne s'exécuteront qu'après ton accord explicite."
            icon={BellRing}
            action={<Badge tone="warning">{pending.length}</Badge>}
          />
          <div className="space-y-2.5">
            {pending.map((conf) => {
              const isBusy = busy === conf.id
              const inner = (conf.payload?.payload || {}) as Record<string, unknown>
              return (
                <div key={conf.id} className="rounded-xl p-3.5" style={{ background: 'var(--bg-elevated)', border: '1px solid color-mix(in srgb, var(--warning) 30%, transparent)' }}>
                  <div className="flex flex-col md:flex-row md:items-center gap-3">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-[13px] font-semibold" style={{ color: 'var(--text-primary)' }}>{conf.title}</span>
                        <Badge tone="warning">{conf.kind === 'task' ? 'Action à exécuter' : conf.kind}</Badge>
                        <span className="text-[11px]" style={{ color: 'var(--text-muted)' }}>{relativeTime(conf.created_at)}</span>
                      </div>
                      <div className="text-[12px] mt-1" style={{ color: 'var(--text-secondary)' }}>{conf.description}</div>
                      {Object.keys(inner).length > 0 && (
                        <details className="mt-2">
                          <summary className="text-[11.5px] cursor-pointer" style={{ color: 'var(--accent)' }}>Voir les détails de l'action</summary>
                          <pre className="code-block mt-2 max-h-40 overflow-y-auto">{JSON.stringify(inner, null, 2)}</pre>
                        </details>
                      )}
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <Button variant="danger" icon={X} loading={isBusy} onClick={() => void resolve(conf, false)}>Refuser</Button>
                      <Button variant="primary" icon={CheckCircle2} loading={isBusy} onClick={() => void resolve(conf, true)}>Approuver et exécuter</Button>
                    </div>
                  </div>
                </div>
              )
            })}
          </div>
        </Card>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div className="xl:col-span-8 space-y-4">
          <Card>
            <CardTitle
              title="Accès aux fichiers"
              subtitle="Lecture, surveillance, organisation, déplacement, renommage et suppression."
              icon={ShieldCheck}
              action={
                <Button size="sm" variant="ghost" icon={BellRing} onClick={openConfirmations}>
                  Confirmations ({pending.length})
                </Button>
              }
            />
            <div className="space-y-2.5">{fileCaps.map(renderRow)}</div>
          </Card>
          <Card>
            <CardTitle
              title="Réseau, IA et système"
              subtitle="Les services distants sont refusés par défaut : rien n'est envoyé sans ton autorisation."
              icon={Globe}
            />
            <div className="space-y-2.5">{systemCaps.map(renderRow)}</div>
          </Card>
        </div>

        <div className="xl:col-span-4">
          <Card className="h-full">
            <CardTitle
              title="Historique des décisions"
              subtitle="Chaque demande, refus et approbation est journalisé localement."
              icon={History}
            />
            {events.length === 0 ? (
              <EmptyState icon={History} title="Aucun événement" description="Les changements de permission et confirmations apparaîtront ici." />
            ) : (
              <div className="space-y-2.5 max-h-[560px] overflow-y-auto pr-1">
                {events.slice(0, 40).map((event) => (
                  <div key={event.id} className="flex items-start gap-2.5">
                    <span
                      className="mt-1.5 h-2 w-2 rounded-full shrink-0"
                      style={{
                        background:
                          event.outcome === 'denied'
                            ? 'var(--danger)'
                            : event.outcome === 'pending'
                              ? 'var(--warning)'
                              : event.outcome === 'approved' || event.outcome === 'allowed'
                                ? 'var(--success)'
                                : 'var(--info)',
                      }}
                    />
                    <div className="min-w-0 flex-1">
                      <div className="text-[12.5px]" style={{ color: 'var(--text-primary)' }}>
                        {event.label || event.capability}
                      </div>
                      <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                        {event.action.replace(/_/g, ' ')} · {event.outcome} · {formatDateTime(event.created_at)}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      </div>
    </div>
  )
}
