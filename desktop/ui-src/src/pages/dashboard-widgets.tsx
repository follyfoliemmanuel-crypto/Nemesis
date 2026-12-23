import {
  Activity,
  ArrowRight,
  BellRing,
  Bot,
  CheckCircle2,
  Cloud,
  CloudOff,
  FolderOpen,
  FolderSearch,
  ListChecks,
  Play,
  ScanSearch,
  ShieldCheck,
  Sparkles,
  Wand2,
  Wifi,
  WifiOff,
} from 'lucide-react'
import logo from '../assets/logo.png'
import { call } from '../lib/bridge'
import { useApp } from '../lib/app-context'
import { useTask } from '../lib/actions'
import { dayLabel, levelTone, relativeTime, statusLabel } from '../lib/format'
import type { DashboardData, TaskEnvelope } from '../types'
import { Badge, Button, Card, CardTitle, EmptyState, IconButton } from '../components/ui'

export function HeroWidget() {
  const { boot, navigate, notify, refresh } = useApp()
  const { busy, run } = useTask()
  const name = boot.dashboard.assistant_name || boot.config.assistant_name || 'NEMESIS'
  const hour = new Date().getHours()
  const greeting = hour >= 5 && hour < 18 ? 'Bonjour' : 'Bonsoir'
  const online = boot.network.online
  const firstFolder = boot.dashboard.watcher.watched_folders[0]

  const scan = async () => {
    const res = await run<TaskEnvelope>(
      'scan',
      () => call<TaskEnvelope>('scan_folder', firstFolder),
      {
        success: (r) => `${String(r.result?.total_files ?? 0)} fichier(s) analysé(s) dans ${String(r.result?.folder ?? 'le dossier')}.`,
      }
    )
    if (res && res.status !== 'completed') {
      // message déjà notifié par useTask
    }
  }

  const previewSort = async () => {
    const res = await run<TaskEnvelope & { result: { files_to_move?: number; total_files?: number; error?: string } }>(
      'preview',
      () => call('sort_folder', firstFolder, true) as Promise<TaskEnvelope & { result: { files_to_move?: number; total_files?: number } }>,
      {
        success: (r) => {
          const count = Number(r.result?.files_to_move ?? 0)
          return `Aperçu prêt : ${count} fichier(s) seraient classés (aucun fichier modifié).`
        },
      }
    )
    void res
    void refresh
  }

  const createPingRule = () => {
    void notify
    navigate('workflows')
  }

  if (busy) {
    // le spinner est géré par les boutons
  }

  return (
    <div className="hero-card p-6 md:p-7">
      <div className="orb" style={{ width: 260, height: 260, right: -60, top: -90, background: 'rgba(109,74,255,0.5)' }} />
      <div className="orb" style={{ width: 220, height: 220, right: 140, bottom: -120, background: 'rgba(47,125,246,0.42)' }} />
      <div className="relative flex flex-col lg:flex-row items-start lg:items-center gap-6">
        <div className="flex-1 min-w-0">
          <div className="flex flex-wrap items-center gap-2 mb-3">
            <Badge tone={online ? 'info' : 'success'} icon={online ? Wifi : WifiOff}>
              {online ? 'Connecté — mode local prioritaire' : 'Mode local — 100 % hors ligne'}
            </Badge>
            <Badge tone="violet" icon={Sparkles}>
              {boot.app.version ? `v${boot.app.version}` : 'Desktop'}
            </Badge>
          </div>
          <h1 className="text-2xl md:text-3xl font-bold tracking-tight leading-tight">
            {greeting}, je suis{' '}
            <span
              style={{
                background: 'var(--gradient-brand)',
                WebkitBackgroundClip: 'text',
                WebkitTextFillColor: 'transparent',
              }}
            >
              {name}
            </span>
          </h1>
          <p className="text-sm mt-2.5 max-w-2xl leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
            Votre assistant Windows local-first. Vos fichiers, règles et données restent sur ce PC.
            {online
              ? " Les services distants (IA, Cloud, mises à jour) restent inactifs tant que vous ne les autorisez pas."
              : " Aucune connexion n'est nécessaire : tout continue de fonctionner localement."}
          </p>
          <div className="flex flex-wrap gap-2 mt-5">
            <Button variant="primary" icon={ScanSearch} loading={busy === 'scan'} onClick={scan}>
              Analyser mes dossiers
            </Button>
            <Button icon={FolderSearch} loading={busy === 'preview'} onClick={previewSort}>
              Aperçu du tri
            </Button>
            <Button icon={Wand2} onClick={createPingRule}>
              Créer un workflow
            </Button>
            <Button variant="ghost" icon={Bot} onClick={() => navigate('assistant')}>
              Ouvrir l'assistant
            </Button>
          </div>
        </div>
        <div className="shrink-0 self-center lg:self-auto">
          <div
            className="flex h-32 w-32 md:h-40 md:w-40 items-center justify-center rounded-[32px]"
            style={{
              background: 'linear-gradient(140deg, rgba(124,92,255,0.22), rgba(59,130,246,0.12))',
              border: '1px solid var(--border-subtle)',
              boxShadow: 'var(--shadow-glow)',
            }}
          >
            <img src={logo} alt="NEMESIS" className="robot-glow h-24 w-24 md:h-30 md:w-30 object-contain" />
          </div>
        </div>
      </div>
    </div>
  )
}

export function SystemStatusWidget() {
  const { boot, navigate } = useApp()
  const { dashboard } = boot
  const rows: Array<{ label: string; value: string; ok: boolean; icon: typeof Wifi }> = [
    {
      label: 'Surveillance',
      value:
        boot.watcher.mode === 'watchdog' || boot.watcher.mode === 'polling'
          ? `${dashboard.watcher.watched_folders.length} dossier(s) · ${boot.watcher.mode === 'watchdog' ? 'temps réel' : 'scrutation'}`
          : boot.watcher.mode === 'stopped'
            ? 'Arrêtée'
            : String(boot.watcher.mode),
      ok: dashboard.watcher.watched_folders.length > 0,
      icon: FolderOpen,
    },
    {
      label: 'Intelligence artificielle',
      value: !dashboard.ai.provider || dashboard.ai.provider === 'none'
        ? 'Non configurée sur cet ordinateur'
        : `${dashboard.ai.provider_label || 'IA'}${dashboard.ai.available ? '' : ' · indisponible'}`,
      ok: dashboard.ai.available,
      icon: Sparkles,
    },
    {
      label: 'Mode connecté',
      value: dashboard.cloud.available ? 'Actif et en ligne' : 'Désactivé (facultatif)',
      ok: !dashboard.cloud.available || dashboard.cloud.online,
      icon: dashboard.cloud.available ? Cloud : CloudOff,
    },
  ]

  return (
    <Card className="h-full">
      <CardTitle
        title="État du système"
        subtitle="Tout fonctionne localement par défaut."
        icon={Activity}
        action={<IconButton title="Voir les services" icon={ArrowRight} onClick={() => navigate('services')} />}
      />
      <div className="space-y-2.5">
        {rows.map((row) => {
          const Icon = row.icon
          return (
            <div
              key={row.label}
              className="flex items-center gap-3 rounded-xl px-3 py-2.5"
              style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}
            >
              <span
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg"
                style={{ background: 'var(--bg-surface)', color: row.ok ? 'var(--success)' : 'var(--text-muted)' }}
              >
                <Icon size={16} />
              </span>
              <div className="min-w-0 flex-1">
                <div className="text-[11px] uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
                  {row.label}
                </div>
                <div className="text-[13px] font-medium truncate" style={{ color: 'var(--text-primary)' }} title={row.value}>
                  {row.value}
                </div>
              </div>
              <span
                className="h-2 w-2 rounded-full shrink-0"
                style={{ background: row.ok ? 'var(--success)' : 'var(--text-muted)' }}
              />
            </div>
          )
        })}
      </div>
    </Card>
  )
}

export function StatsWidget() {
  const { boot, navigate } = useApp()
  const d = boot.dashboard
  const stats = [
    {
      label: "Activités aujourd'hui",
      value: d.today_events,
      hint: `${d.total_events} événement(s) au journal`,
      icon: Activity,
      tone: 'violet' as const,
      page: 'activity' as const,
    },
    {
      label: 'Règles actives',
      value: `${d.rules.active}/${d.rules.total}`,
      hint: `${d.rules.folder_watch} fichier(s) · ${d.rules.scheduled} planifiée(s)`,
      icon: ListChecks,
      tone: 'info' as const,
      page: 'rules' as const,
    },
    {
      label: 'Tâches exécutées',
      value: d.tasks.total,
      hint: `${d.tasks.completed} réussie(s) · ${d.tasks.failed + d.tasks.rejected} échec(s)`,
      icon: CheckCircle2,
      tone: 'success' as const,
      page: 'activity' as const,
    },
    {
      label: 'Confirmations en attente',
      value: d.confirmations_pending,
      hint: d.confirmations_pending ? 'Action sensible à valider' : 'Rien à valider',
      icon: ShieldCheck,
      tone: d.confirmations_pending ? ('warning' as const) : ('neutral' as const),
      page: 'permissions' as const,
    },
  ]
  return (
    <div className="grid grid-cols-2 xl:grid-cols-4 gap-4">
      {stats.map((stat) => (
        <button
          key={stat.label}
          type="button"
          onClick={() => navigate(stat.page)}
          className="card p-4 text-left transition-transform hover:-translate-y-0.5"
          style={{ cursor: 'pointer' }}
        >
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <div className="text-[11.5px] font-medium uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>
                {stat.label}
              </div>
              <div className="text-[26px] font-bold leading-tight mt-1.5" style={{ color: 'var(--text-primary)' }}>
                {stat.value}
              </div>
              <div className="text-[11.5px] mt-1" style={{ color: 'var(--text-secondary)' }}>
                {stat.hint}
              </div>
            </div>
            <span
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl"
              style={{
                background: 'var(--bg-elevated)',
                color:
                  stat.tone === 'violet'
                    ? 'var(--accent)'
                    : stat.tone === 'info'
                      ? 'var(--info)'
                      : stat.tone === 'success'
                        ? 'var(--success)'
                        : stat.tone === 'warning'
                          ? 'var(--warning)'
                          : 'var(--text-secondary)',
              }}
            >
              <stat.icon size={18} />
            </span>
          </div>
        </button>
      ))}
    </div>
  )
}

export function ActivityChartWidget() {
  const { boot } = useApp()
  const series = boot.dashboard.activity_series
  const max = Math.max(1, ...series.map((point) => point.count))
  const total = series.reduce((sum, point) => sum + point.count, 0)
  const today = new Date().toISOString().slice(0, 10)
  const todayPoint = series.find((p) => p.day === today)

  return (
    <Card className="h-full">
      <CardTitle
        title="Activité des 7 derniers jours"
        subtitle={`${total} événement(s) enregistré(s) localement · ${todayPoint?.count ?? 0} aujourd'hui`}
        icon={Activity}
      />
      <div className="flex items-end gap-3 h-44 pt-2">
        {series.map((point) => {
          const height = Math.max(4, Math.round((point.count / max) * 130))
          const isToday = point.day === today
          return (
            <div key={point.day} className="flex-1 flex flex-col items-center gap-2 group" title={`${point.day} : ${point.count}`}>
              <div className="text-[11px] font-semibold" style={{ color: isToday ? 'var(--accent)' : 'var(--text-muted)' }}>
                {point.count}
              </div>
              <div className="flex-1 w-full flex items-end">
                <div
                  className="w-full rounded-t-lg transition-all"
                  style={{
                    height,
                    background: isToday
                      ? 'var(--gradient-brand)'
                      : 'color-mix(in srgb, var(--accent) 32%, var(--bg-elevated))',
                    minHeight: 6,
                  }}
                />
              </div>
              <div
                className="text-[11px] capitalize"
                style={{ color: isToday ? 'var(--text-primary)' : 'var(--text-secondary)', fontWeight: isToday ? 700 : 500 }}
              >
                {dayLabel(point.day)}
              </div>
            </div>
          )
        })}
      </div>
    </Card>
  )
}

export function ConfirmationsWidget() {
  const { boot, openConfirmations } = useApp()
  const pending = boot.confirmations
  return (
    <Card className="h-full">
      <CardTitle
        title="Actions à confirmer"
        subtitle="Les opérations sensibles attendent votre accord."
        icon={ShieldCheck}
        action={
          pending.length > 0 ? (
            <Badge tone="warning" icon={BellRing}>
              {pending.length}
            </Badge>
          ) : undefined
        }
      />
      {pending.length === 0 ? (
        <EmptyState
          icon={ShieldCheck}
          title="Aucune confirmation en attente"
          description="Les déplacements et renommages demandés apparaîtront ici avant toute exécution."
        />
      ) : (
        <div className="space-y-2.5">
          {pending.slice(0, 4).map((conf) => (
            <button
              key={conf.id}
              type="button"
              onClick={openConfirmations}
              className="w-full text-left rounded-xl px-3.5 py-3 flex items-center gap-3 transition-colors"
              style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)', cursor: 'pointer' }}
            >
              <span
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg"
                style={{ background: 'var(--warning-soft)', color: 'var(--warning)' }}
              >
                <BellRing size={16} />
              </span>
              <div className="min-w-0 flex-1">
                <div className="text-[13px] font-semibold truncate" style={{ color: 'var(--text-primary)' }}>
                  {conf.title}
                </div>
                <div className="text-[11.5px] truncate" style={{ color: 'var(--text-secondary)' }}>
                  {conf.description}
                </div>
              </div>
              <span className="text-[11px] shrink-0" style={{ color: 'var(--text-muted)' }}>
                {relativeTime(conf.created_at)}
              </span>
            </button>
          ))}
          <Button variant="primary" icon={ShieldCheck} className="w-full" onClick={openConfirmations}>
            Examiner les demandes
          </Button>
        </div>
      )}
    </Card>
  )
}

export function RecentActivityWidget() {
  const { boot, navigate } = useApp()
  const logs = boot.dashboard.recent_activity
  const toneColor: Record<string, string> = {
    success: 'var(--success)',
    warning: 'var(--warning)',
    danger: 'var(--danger)',
    neutral: 'var(--text-muted)',
    info: 'var(--info)',
  }
  return (
    <Card className="h-full">
      <CardTitle
        title="Activité récente"
        subtitle="Journal local de NEMESIS"
        icon={Activity}
        action={
          <Button size="sm" variant="ghost" icon={ArrowRight} onClick={() => navigate('activity')}>
            Tout voir
          </Button>
        }
      />
      {logs.length === 0 ? (
        <EmptyState
          icon={Activity}
          title="Aucune activité pour le moment"
          description="Lancez une analyse ou créez une règle pour voir les événements apparaître ici."
        />
      ) : (
        <div className="space-y-2.5">
          {logs.map((log) => (
            <div key={log.id} className="flex items-start gap-3">
              <span
                className="mt-1.5 h-2 w-2 shrink-0 rounded-full"
                style={{ background: toneColor[levelTone(log.level)] }}
              />
              <div className="min-w-0 flex-1">
                <div className="text-[13px] leading-snug" style={{ color: 'var(--text-primary)' }}>
                  {log.message}
                </div>
                <div className="text-[11px] mt-0.5 flex items-center gap-2" style={{ color: 'var(--text-muted)' }}>
                  <span className="font-mono-code">{log.event_type}</span>
                  <span>·</span>
                  <span>{relativeTime(log.created_at)}</span>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </Card>
  )
}

export function RulesOverviewWidget() {
  const { boot, navigate } = useApp()
  const d = boot.dashboard
  const folders = d.watcher.watched_folders
  const runs = d.recent_runs
  return (
    <Card className="h-full">
      <CardTitle
        title="Automatisations & dossiers"
        subtitle={`${d.rules.active} règle(s) active(s) sur ${d.rules.total}`}
        icon={ListChecks}
        action={
          <Button size="sm" variant="ghost" icon={ArrowRight} onClick={() => navigate('rules')}>
            Gérer
          </Button>
        }
      />
      <div className="space-y-3">
        <div>
          <div className="flex items-center justify-between text-[11.5px] mb-1.5" style={{ color: 'var(--text-secondary)' }}>
            <span>Règles activées</span>
            <span>
              {d.rules.active}/{d.rules.total}
            </span>
          </div>
          <div className="progress-track">
            <div
              className="progress-fill"
              style={{ width: `${d.rules.total ? Math.round((d.rules.active / d.rules.total) * 100) : 0}%` }}
            />
          </div>
          <div className="flex flex-wrap gap-2 mt-3">
            <Badge tone="info" icon={FolderOpen}>
              {d.rules.folder_watch} nouveau fichier
            </Badge>
            <Badge tone="violet" icon={Play}>
              {d.rules.scheduled} planifiée(s)
            </Badge>
            <Badge tone="neutral">{d.rules.manual} manuelle(s)</Badge>
          </div>
        </div>
        <div>
          <div className="text-[11.5px] font-semibold uppercase tracking-wide mb-2" style={{ color: 'var(--text-muted)' }}>
            Dossiers surveillés
          </div>
          {folders.length === 0 ? (
            <div className="text-xs" style={{ color: 'var(--text-secondary)' }}>
              Aucun dossier configuré.
            </div>
          ) : (
            <div className="space-y-1.5">
              {folders.slice(0, 3).map((folder) => (
                <div
                  key={folder}
                  className="flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-[12px]"
                  style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
                  title={folder}
                >
                  <FolderOpen size={14} className="shrink-0" style={{ color: 'var(--accent)' }} />
                  <span className="truncate font-mono-code text-[11.5px]">{folder}</span>
                </div>
              ))}
            </div>
          )}
        </div>
        {runs.length > 0 && (
          <div>
            <div className="text-[11.5px] font-semibold uppercase tracking-wide mb-2" style={{ color: 'var(--text-muted)' }}>
              Dernières exécutions de règles
            </div>
            <div className="space-y-1.5">
              {runs.slice(0, 3).map((run) => (
                <div key={run.id} className="flex items-center justify-between gap-2 text-[12px]">
                  <span className="truncate" style={{ color: 'var(--text-primary)' }}>
                    {run.message || run.rule_id}
                  </span>
                  <Badge
                    tone={
                      run.status === 'completed'
                        ? 'success'
                        : run.status === 'pending_confirmation'
                          ? 'warning'
                          : run.status === 'failed' || run.status === 'rejected'
                            ? 'danger'
                            : 'neutral'
                    }
                  >
                    {statusLabel(run.status)}
                  </Badge>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </Card>
  )
}
