import { useCallback, useEffect, useMemo, useState } from 'react'
import { Activity as ActivityIcon, Archive, BellRing, History, ListChecks, RefreshCw, Search, ShieldCheck } from 'lucide-react'
import { call } from '../lib/bridge'
import { errMessage, useApp } from '../lib/app-context'
import { formatDateTime, levelTone, relativeTime, statusLabel } from '../lib/format'
import type { ActivityPayload } from '../types'
import { Badge, Button, Card, CardTitle, EmptyState, IconButton } from '../components/ui'
import { cn } from '../lib/cn'

type Tab = 'logs' | 'runs' | 'batches' | 'confirmations' | 'permissions'

const LEVEL_LABELS: Record<string, string> = { INFO: 'Info', WARNING: 'Attention', ERROR: 'Erreur' }
const LEVELS = ['Tous', 'INFO', 'WARNING', 'ERROR'] as const

export function ActivityPage() {
  const { boot, refresh, notify } = useApp()
  const [tab, setTab] = useState<Tab>('logs')
  const [level, setLevel] = useState<string>('Tous')
  const [search, setSearch] = useState('')
  const [data, setData] = useState<ActivityPayload>(boot.activity)
  const [loading, setLoading] = useState(false)

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true)
      try {
        const result = await call<ActivityPayload>('list_activity', 400, level === 'Tous' ? null : level)
        setData(result)
      } catch (e) {
        notify('error', errMessage(e))
      } finally {
        setLoading(false)
      }
    },
    [level, notify]
  )

  useEffect(() => {
    void load()
  }, [load, boot.dashboard.total_events])

  const logs = useMemo(() => {
    const term = search.trim().toLowerCase()
    return data.logs.filter((log) => {
      if (level !== 'Tous' && log.level.toUpperCase() !== level) return false
      if (!term) return true
      return (
        log.message.toLowerCase().includes(term) ||
        log.event_type.toLowerCase().includes(term) ||
        JSON.stringify(log.details || {}).toLowerCase().includes(term)
      )
    })
  }, [data.logs, level, search])

  const tabs: Array<{ id: Tab; label: string; icon: typeof ActivityIcon; count: number }> = [
    { id: 'logs', label: 'Journal', icon: ActivityIcon, count: data.logs.length },
    { id: 'runs', label: 'Règles', icon: ListChecks, count: data.rule_runs.length },
    { id: 'batches', label: 'Lots de fichiers', icon: Archive, count: data.batches.length },
    { id: 'confirmations', label: 'Confirmations', icon: BellRing, count: data.confirmations.length },
    { id: 'permissions', label: 'Permissions', icon: ShieldCheck, count: data.permission_events.length },
  ]

  const toneColor: Record<string, string> = {
    success: 'var(--success)',
    warning: 'var(--warning)',
    danger: 'var(--danger)',
    neutral: 'var(--text-muted)',
    info: 'var(--info)',
  }

  const runTone = (status: string) =>
    status === 'completed'
      ? 'success'
      : status === 'pending_confirmation'
        ? 'warning'
        : status === 'skipped'
          ? 'neutral'
          : 'danger'

  return (
    <div className="space-y-4">
      <Card>
        <CardTitle
          title="Détail des actions"
          subtitle="Journal local, exécutions de règles, lots annulables, confirmations et décisions de permissions. Rien n'est envoyé ailleurs sans activation du mode connecté."
          icon={History}
          action={
            <Button size="sm" icon={RefreshCw} loading={loading} onClick={() => { void load(); void refresh() }}>
              Actualiser
            </Button>
          }
        />
        <div className="flex flex-wrap gap-2">
          {tabs.map((item) => {
            const Icon = item.icon
            return (
              <button
                key={item.id}
                type="button"
                className={cn('tab inline-flex items-center gap-1.5', tab === item.id && 'tab-active')}
                onClick={() => setTab(item.id)}
              >
                <Icon size={14} />
                {item.label}
                <span className="text-[10.5px] opacity-70">{item.count}</span>
              </button>
            )
          })}
        </div>
      </Card>

      {tab === 'logs' && (
        <Card>
          <div className="flex flex-col md:flex-row md:items-center gap-3 mb-4">
            <div className="flex items-center gap-1.5">
              {LEVELS.map((item) => (
                <button
                  key={item}
                  type="button"
                  onClick={() => setLevel(item)}
                  className="rounded-[var(--radius-control)] px-2.5 py-1.5 text-[11.5px] font-semibold"
                  style={{
                    background: level === item ? 'var(--accent-soft)' : 'var(--bg-elevated)',
                    color: level === item ? 'var(--accent)' : 'var(--text-secondary)',
                    border: `1px solid ${level === item ? 'color-mix(in srgb, var(--accent) 35%, transparent)' : 'var(--border-subtle)'}`,
                    cursor: 'pointer',
                  }}
                >
                  {LEVEL_LABELS[item] ?? item}
                </button>
              ))}
            </div>
            <div className="relative flex-1">
              <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: 'var(--text-muted)' }} />
              <input
                className="input pl-9!"
                placeholder="Rechercher un message, un type d'événement, un détail…"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            </div>
          </div>
          {logs.length === 0 ? (
            <EmptyState icon={ActivityIcon} title="Aucun événement" description="Modifie les filtres ou lance une action pour générer de l'activité." />
          ) : (
            <div className="space-y-1">
              {logs.map((log) => (
                <details key={log.id} className="group rounded-xl" style={{ border: '1px solid transparent' }}>
                  <summary
                    className="flex items-start gap-3 rounded-xl px-3 py-2.5 cursor-pointer list-none hover:bg-[var(--bg-hover)]"
                  >
                    <span className="mt-1.5 h-2 w-2 rounded-full shrink-0" style={{ background: toneColor[levelTone(log.level)] }} />
                    <div className="min-w-0 flex-1">
                      <div className="text-[13px] leading-snug" style={{ color: 'var(--text-primary)' }}>{log.message}</div>
                      <div className="text-[11px] mt-0.5 flex flex-wrap items-center gap-2" style={{ color: 'var(--text-muted)' }}>
                        <span>{formatDateTime(log.created_at)}</span>
                        {log.synced ? <Badge tone="neutral">Synchronisé</Badge> : null}
                      </div>
                    </div>
                    <Badge
                      tone={
                        log.level.toUpperCase() === 'ERROR'
                          ? 'danger'
                          : log.level.toUpperCase() === 'WARNING'
                            ? 'warning'
                            : 'info'
                      }
                    >
                      {LEVEL_LABELS[log.level.toUpperCase()] ?? log.level}
                    </Badge>
                  </summary>
                  {log.details && Object.keys(log.details).length > 0 && (
                    <div className="px-3 pb-3 pl-8">
                      <pre className="code-block max-h-52 overflow-y-auto">{JSON.stringify(log.details, null, 2)}</pre>
                    </div>
                  )}
                </details>
              ))}
            </div>
          )}
        </Card>
      )}

      {tab === 'runs' && (
        <Card>
          <CardTitle title="Exécutions de règles" subtitle="Déclencheurs manuels, fichiers et planifications." icon={ListChecks} />
          {data.rule_runs.length === 0 ? (
            <EmptyState icon={ListChecks} title="Aucune exécution de règle" description="Active une règle ou exécute-la manuellement pour voir son résultat ici." />
          ) : (
            <div className="space-y-2">
              {data.rule_runs.map((run) => (
                <div key={run.id} className="flex flex-col sm:flex-row sm:items-center gap-2 rounded-xl px-3.5 py-3" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                  <div className="min-w-0 flex-1">
                    <div className="text-[13px] font-medium" style={{ color: 'var(--text-primary)' }}>{run.message || 'Exécution de règle'}</div>
                    <div className="text-[11px] mt-0.5" style={{ color: 'var(--text-muted)' }}>
                      {statusLabel(run.trigger)} · {formatDateTime(run.started_at)} · règle <span className="font-mono-code">{run.rule_id}</span>
                    </div>
                  </div>
                  <Badge tone={runTone(run.status)}>{statusLabel(run.status)}</Badge>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {tab === 'batches' && (
        <Card>
          <CardTitle title="Lots de fichiers" subtitle="Déplacements et renommages réversibles. L'annulation se fait depuis la page Fichiers." icon={Archive} />
          {data.batches.length === 0 ? (
            <EmptyState icon={Archive} title="Aucun lot enregistré" description="Les opérations réelles de classement, déplacement et renommage créent des lots annulables." />
          ) : (
            <div className="space-y-2">
              {data.batches.map((batch) => (
                <div key={batch.batch_id} className="flex items-center gap-3 rounded-xl px-3.5 py-3" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                  <span className="flex h-8 w-8 items-center justify-center rounded-lg" style={{ background: 'var(--bg-surface)', color: 'var(--accent)' }}>
                    <Archive size={15} />
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="font-mono-code text-[12px] truncate" style={{ color: 'var(--text-primary)' }}>{batch.batch_id}</div>
                    <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>{formatDateTime(batch.created_at)}</div>
                  </div>
                  <Badge tone={batch.active > 0 ? 'info' : 'neutral'}>{batch.active}/{batch.total} actif(s)</Badge>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {tab === 'confirmations' && (
        <Card>
          <CardTitle title="Confirmations" subtitle="Demandes d'action soumises à ton accord, en attente ou déjà traitées." icon={BellRing} />
          {data.confirmations.length === 0 ? (
            <EmptyState icon={BellRing} title="Aucune confirmation" description="Les actions sensibles (déplacements, renommages) demandent ton accord ici." />
          ) : (
            <div className="space-y-2">
              {data.confirmations.map((conf) => (
                <div key={conf.id} className="flex flex-col sm:flex-row sm:items-center gap-2 rounded-xl px-3.5 py-3" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                  <div className="min-w-0 flex-1">
                    <div className="text-[13px] font-medium" style={{ color: 'var(--text-primary)' }}>{conf.title}</div>
                    <div className="text-[11.5px] mt-0.5" style={{ color: 'var(--text-secondary)' }}>{conf.description}</div>
                    <div className="text-[11px] mt-1" style={{ color: 'var(--text-muted)' }}>
                      Demande : {formatDateTime(conf.created_at)}
                      {conf.resolved_at ? ` · Traitée : ${formatDateTime(conf.resolved_at)}` : ''} · <span className="font-mono-code">{conf.id}</span>
                    </div>
                  </div>
                  <Badge
                    tone={
                      conf.status === 'pending'
                        ? 'warning'
                        : conf.status === 'approved'
                          ? 'success'
                          : conf.status === 'denied'
                            ? 'danger'
                            : 'neutral'
                    }
                  >
                    {conf.status === 'pending' ? 'En attente' : conf.status === 'approved' ? 'Approuvée' : conf.status === 'denied' ? 'Refusée' : conf.status}
                  </Badge>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {tab === 'permissions' && (
        <Card>
          <CardTitle title="Décisions de permissions" subtitle="Historique local des demandes, refus et validations." icon={ShieldCheck} />
          {data.permission_events.length === 0 ? (
            <EmptyState icon={ShieldCheck} title="Aucun événement de permission" />
          ) : (
            <div className="space-y-2">
              {data.permission_events.map((event) => (
                <div key={event.id} className="flex items-center gap-3 rounded-xl px-3.5 py-2.5" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                  <div className="min-w-0 flex-1">
                    <div className="text-[12.5px] font-medium" style={{ color: 'var(--text-primary)' }}>{event.label || event.capability}</div>
                    <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                      {event.action.replace(/_/g, ' ')} · {relativeTime(event.created_at)}
                    </div>
                  </div>
                  <Badge tone={event.outcome === 'denied' ? 'danger' : event.outcome === 'pending' ? 'warning' : event.outcome === 'approved' || event.outcome === 'allowed' ? 'success' : 'info'}>
                    {event.outcome}
                  </Badge>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}
    </div>
  )
}
