import { useState } from 'react'
import {
  CalendarClock,
  ChevronDown,
  Clock,
  FolderOpen,
  Hand,
  ListChecks,
  Pencil,
  Play,
  Plus,
  Shield,
  Trash2,
  History,
  Zap,
} from 'lucide-react'
import { call } from '../lib/bridge'
import { errMessage, useApp } from '../lib/app-context'
import { actionSummary, conditionSummary, formatDateTime, relativeTime, statusLabel, triggerLabel } from '../lib/format'
import type { Rule, RuleDraft, RuleRun } from '../types'
import { Alert, Badge, Button, Card, CardTitle, EmptyState, IconButton, Modal, Toggle } from '../components/ui'
import { RuleEditor } from '../components/RuleEditor'
import { cn } from '../lib/cn'

type Filter = 'all' | 'folder.watch' | 'schedule.cron' | 'manual'

export function RulesPage() {
  const { boot, refresh, notify, openConfirmations } = useApp()
  const folders = boot.dashboard.watcher.watched_folders
  const [filter, setFilter] = useState<Filter>('all')
  const [editing, setEditing] = useState<Rule | 'new' | null>(null)
  const [deleting, setDeleting] = useState<Rule | null>(null)
  const [busyId, setBusyId] = useState<string | null>(null)
  const [expanded, setExpanded] = useState<string | null>(null)
  const [runs, setRuns] = useState<Record<string, RuleRun[]>>({})
  const [loadingRuns, setLoadingRuns] = useState<string | null>(null)

  const rules = boot.rules
  const filtered = filter === 'all' ? rules : rules.filter((rule) => rule.trigger_type === filter)

  const counts = {
    all: rules.length,
    'folder.watch': rules.filter((r) => r.trigger_type === 'folder.watch').length,
    'schedule.cron': rules.filter((r) => r.trigger_type === 'schedule.cron').length,
    manual: rules.filter((r) => r.trigger_type === 'manual').length,
  }

  const saveRule = async (draft: RuleDraft): Promise<boolean> => {
    if (!editing) return false
    try {
      if (editing === 'new') {
        await call('create_rule', draft)
        notify('success', `Règle « ${draft.name} » créée.`)
      } else {
        await call('update_rule', editing.id, draft)
        notify('success', `Règle « ${draft.name} » mise à jour.`)
      }
      setEditing(null)
      await refresh()
      return true
    } catch (e) {
      notify('error', errMessage(e))
      return false
    }
  }

  const toggleRule = async (rule: Rule, value: boolean) => {
    setBusyId(rule.id)
    try {
      await call('toggle_rule', rule.id, value)
      notify('success', value ? `Règle « ${rule.name} » activée.` : `Règle « ${rule.name} » désactivée.`)
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusyId(null)
    }
  }

  const runRule = async (rule: Rule) => {
    setBusyId(rule.id)
    try {
      const res = await call<{ status: string; message: string }>('run_rule', rule.id)
      if (res.status === 'pending_confirmation') {
        notify('info', `Règle « ${rule.name} » : confirmation requise pour exécuter l'action.`)
        await refresh()
        openConfirmations()
      } else if (res.status === 'completed') {
        notify('success', res.message || `Règle « ${rule.name} » exécutée.`)
        await refresh()
      } else if (res.status === 'skipped') {
        notify('info', res.message || 'Règle ignorée.')
        await refresh()
      } else {
        notify('error', res.message || `La règle « ${rule.name} » a échoué.`)
        await refresh()
      }
      if (expanded === rule.id) await loadRuns(rule.id, true)
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusyId(null)
    }
  }

  const loadRuns = async (ruleId: string, force = false) => {
    if (!force && runs[ruleId]) return
    setLoadingRuns(ruleId)
    try {
      const detail = await call<Rule>('get_rule', ruleId)
      setRuns((prev) => ({ ...prev, [ruleId]: detail?.runs || [] }))
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setLoadingRuns(null)
    }
  }

  const toggleExpand = async (rule: Rule) => {
    if (expanded === rule.id) {
      setExpanded(null)
      return
    }
    setExpanded(rule.id)
    await loadRuns(rule.id)
  }

  const confirmDelete = async () => {
    if (!deleting) return
    setBusyId(deleting.id)
    try {
      await call('delete_rule', deleting.id)
      notify('success', `Règle « ${deleting.name} » supprimée.`)
      setDeleting(null)
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusyId(null)
    }
  }

  const triggerIcon = (type: string) => (type === 'folder.watch' ? FolderOpen : type === 'schedule.cron' ? CalendarClock : Hand)

  return (
    <div className="space-y-4">
      <Card>
        <CardTitle
          title="Moteur de règles local"
          subtitle="Chaque règle combine un déclencheur, des conditions, une action sûre et un périmètre. Elles s'exécutent sur votre PC, même hors ligne."
          icon={ListChecks}
          action={
            <Button variant="primary" icon={Plus} onClick={() => setEditing('new')}>
              Nouvelle règle
            </Button>
          }
        />
        <div className="flex flex-wrap items-center gap-2">
          {(
            [
              ['all', 'Toutes'],
              ['folder.watch', 'Nouveau fichier'],
              ['schedule.cron', 'Planifiées'],
              ['manual', 'Manuelles'],
            ] as Array<[Filter, string]>
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              className={cn('tab', filter === key && 'tab-active')}
              onClick={() => setFilter(key)}
            >
              {label} · {counts[key]}
            </button>
          ))}
        </div>
      </Card>

      {rules.length === 0 ? (
        <Card>
          <EmptyState
            icon={ListChecks}
            title="Aucune règle définie"
            description="Créez votre première règle pour automatiser le classement, l'analyse ou la notification lors de nouveaux fichiers."
            action={<Button variant="primary" icon={Plus} onClick={() => setEditing('new')}>Créer une règle</Button>}
          />
        </Card>
      ) : filtered.length === 0 ? (
        <Card>
          <EmptyState icon={ListChecks} title="Aucune règle dans cette catégorie" description="Changez de filtre ou créez une nouvelle règle." />
        </Card>
      ) : (
        <div className="space-y-3">
          {filtered.map((rule) => {
            const TriggerIcon = triggerIcon(rule.trigger_type)
            const conditions = conditionSummary(rule.conditions)
            const isBusy = busyId === rule.id
            const isOpen = expanded === rule.id
            const lastRun = rule.last_run
            return (
              <Card key={rule.id} padded={false} className="overflow-hidden">
                <div className="p-4 md:p-5">
                  <div className="flex flex-col md:flex-row md:items-start gap-4">
                    <span
                      className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl"
                      style={{
                        background: rule.enabled ? 'var(--accent-soft)' : 'var(--bg-elevated)',
                        color: rule.enabled ? 'var(--accent)' : 'var(--text-muted)',
                      }}
                    >
                      <TriggerIcon size={19} />
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-[14.5px] font-semibold" style={{ color: 'var(--text-primary)' }}>
                          {rule.name}
                        </h3>
                        <Badge tone={rule.enabled ? 'success' : 'neutral'}>{rule.enabled ? 'Active' : 'Désactivée'}</Badge>
                        <Badge tone={rule.policy === 'auto' ? 'warning' : 'neutral'} icon={Shield}>
                          {rule.policy === 'auto' ? 'Exécution automatique' : 'Respecte les permissions'}
                        </Badge>
                        {rule.trigger_type === 'schedule.cron' && rule.next_run_at && (
                          <Badge tone="violet" icon={Clock}>Prochaine : {formatDateTime(rule.next_run_at)}</Badge>
                        )}
                      </div>
                      {rule.description && (
                        <p className="text-[12.5px] mt-1" style={{ color: 'var(--text-secondary)' }}>{rule.description}</p>
                      )}
                      <div className="mt-3 grid grid-cols-1 lg:grid-cols-3 gap-2 text-[12px]">
                        <div className="rounded-xl px-3 py-2" style={{ background: 'var(--bg-elevated)' }}>
                          <div className="text-[10.5px] uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Déclencheur</div>
                          <div className="mt-0.5" style={{ color: 'var(--text-primary)' }}>{triggerLabel(rule.trigger_type, rule.trigger)}</div>
                        </div>
                        <div className="rounded-xl px-3 py-2" style={{ background: 'var(--bg-elevated)' }}>
                          <div className="text-[10.5px] uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Action</div>
                          <div className="mt-0.5" style={{ color: 'var(--text-primary)' }}>{actionSummary(rule)}</div>
                        </div>
                        <div className="rounded-xl px-3 py-2" style={{ background: 'var(--bg-elevated)' }}>
                          <div className="text-[10.5px] uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Périmètre</div>
                          <div className="mt-0.5 truncate" style={{ color: 'var(--text-primary)' }} title={(rule.scope?.folders || []).join(', ')}>
                            {rule.scope?.folders?.length ? `${rule.scope.folders.length} dossier(s) défini(s)` : 'Tous les dossiers surveillés'}
                          </div>
                        </div>
                      </div>
                      {conditions.length > 0 && (
                        <div className="flex flex-wrap gap-1.5 mt-2.5">
                          {conditions.map((condition) => (
                            <Badge key={condition} tone="info">{condition}</Badge>
                          ))}
                        </div>
                      )}
                      {lastRun && (
                        <div className="text-[11.5px] mt-2.5" style={{ color: 'var(--text-muted)' }}>
                          Dernière exécution : {relativeTime(lastRun.finished_at || lastRun.started_at)} ·{' '}
                          <span
                            style={{
                              color:
                                lastRun.status === 'completed'
                                  ? 'var(--success)'
                                  : lastRun.status === 'pending_confirmation'
                                    ? 'var(--warning)'
                                    : lastRun.status === 'skipped'
                                      ? 'var(--text-secondary)'
                                      : 'var(--danger)',
                            }}
                          >
                            {statusLabel(lastRun.status)}
                          </span>
                          {lastRun.message ? ` — ${lastRun.message}` : ''}
                        </div>
                      )}
                    </div>
                    <div className="flex md:flex-col items-center md:items-end gap-2 shrink-0">
                      <div className="flex items-center gap-2">
                        <Toggle checked={rule.enabled} onChange={(value) => void toggleRule(rule, value)} disabled={isBusy} label={`Activer ${rule.name}`} />
                        <span className="text-[11.5px] md:hidden" style={{ color: 'var(--text-secondary)' }}>{rule.enabled ? 'Active' : 'Désactivée'}</span>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <Button size="sm" variant="primary" icon={Play} loading={isBusy} onClick={() => void runRule(rule)}>
                          Exécuter
                        </Button>
                        <IconButton title="Modifier" icon={Pencil} onClick={() => setEditing(rule)} disabled={isBusy} />
                        <IconButton title="Supprimer" icon={Trash2} onClick={() => setDeleting(rule)} disabled={isBusy} />
                      </div>
                    </div>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => void toggleExpand(rule)}
                  className="w-full flex items-center justify-between px-4 md:px-5 py-2.5 text-[12px] font-medium"
                  style={{ borderTop: '1px solid var(--border-subtle)', background: 'var(--bg-elevated)', color: 'var(--text-secondary)', cursor: 'pointer' }}
                >
                  <span className="flex items-center gap-2">
                    <History size={14} />
                    Historique d'exécution
                  </span>
                  <ChevronDown size={15} style={{ transform: isOpen ? 'rotate(180deg)' : 'none', transition: 'transform 0.15s' }} />
                </button>
                {isOpen && (
                  <div className="px-4 md:px-5 py-3" style={{ borderTop: '1px solid var(--border-subtle)' }}>
                    {loadingRuns === rule.id && !runs[rule.id] ? (
                      <div className="hint">Chargement de l'historique…</div>
                    ) : !runs[rule.id] || runs[rule.id].length === 0 ? (
                      <div className="hint">Aucune exécution enregistrée pour cette règle.</div>
                    ) : (
                      <div className="space-y-2">
                        {runs[rule.id].slice(0, 10).map((run) => (
                          <div key={run.id} className="flex items-start justify-between gap-3 text-[12px]">
                            <div className="min-w-0">
                              <div style={{ color: 'var(--text-primary)' }}>{run.message || 'Exécution'}</div>
                              <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                                {formatDateTime(run.started_at)} · {triggerLabel(run.trigger, {})}
                              </div>
                            </div>
                            <Badge
                              tone={
                                run.status === 'completed'
                                  ? 'success'
                                  : run.status === 'pending_confirmation'
                                    ? 'warning'
                                    : run.status === 'skipped'
                                      ? 'neutral'
                                      : 'danger'
                              }
                            >
                              {statusLabel(run.status)}
                            </Badge>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </Card>
            )
          })}
        </div>
      )}

      {editing && (
        <Modal
          title={editing === 'new' ? 'Nouvelle règle' : `Modifier « ${editing.name} »`}
          subtitle="Les règles sont stockées et exécutées localement. Aucune action destructive n'est possible."
          onClose={() => setEditing(null)}
          size="lg"
        >
          <RuleEditor
            key={editing === 'new' ? 'new-rule' : editing.id}
            initial={editing === 'new' ? undefined : editing}
            folders={folders}
            onSubmit={saveRule}
            onCancel={() => setEditing(null)}
            submitLabel={editing === 'new' ? 'Créer la règle' : 'Enregistrer les modifications'}
          />
        </Modal>
      )}

      {deleting && (
        <Modal
          title="Supprimer la règle ?"
          subtitle="Seule la règle est supprimée : vos fichiers et l'historique d'activité sont conservés."
          onClose={() => setDeleting(null)}
          size="sm"
          footer={
            <>
              <Button variant="ghost" onClick={() => setDeleting(null)} disabled={busyId === deleting.id}>Annuler</Button>
              <Button variant="danger" icon={Trash2} loading={busyId === deleting.id} onClick={() => void confirmDelete()}>
                Supprimer définitivement
              </Button>
            </>
          }
        >
          <Alert tone="warning" title={`Règle « ${deleting.name} »`}>
            Cette action retire définitivement la règle du moteur local. Elle ne supprime aucun fichier.
          </Alert>
        </Modal>
      )}
    </div>
  )
}

export function AutomationsPage() {
  const { boot, refresh, notify, openConfirmations, navigate } = useApp()
  const [busy, setBusy] = useState<string | null>(null)
  const rules = boot.rules
  const autoRules = rules.filter((r) => r.trigger_type !== 'manual')
  const manualRules = rules.filter((r) => r.trigger_type === 'manual')
  const scheduled = rules.filter((r) => r.trigger_type === 'schedule.cron' && r.enabled)

  const toggle = async (rule: Rule, value: boolean) => {
    setBusy(rule.id)
    try {
      await call('toggle_rule', rule.id, value)
      notify('success', value ? `« ${rule.name} » activée.` : `« ${rule.name} » désactivée.`)
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const runNow = async (rule: Rule) => {
    setBusy(rule.id)
    try {
      const res = await call<{ status: string; message: string }>('run_rule', rule.id)
      if (res.status === 'pending_confirmation') {
        notify('info', "Confirmation requise pour exécuter cette règle.")
        await refresh()
        openConfirmations()
      } else if (res.status === 'completed') {
        notify('success', res.message || 'Règle exécutée.')
        await refresh()
      } else if (res.status === 'skipped') {
        notify('info', res.message || 'Règle ignorée.')
        await refresh()
      } else {
        notify('error', res.message || "La règle a échoué.")
        await refresh()
      }
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const queueResult = boot.confirmations.filter((c) => c.kind === 'task').length

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card>
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl" style={{ background: 'var(--success-soft)', color: 'var(--success)' }}>
              <FolderOpen size={19} />
            </span>
            <div>
              <div className="text-[11.5px] uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Surveillance locale</div>
              <div className="text-[15px] font-semibold" style={{ color: 'var(--text-primary)' }}>
                {boot.watcher.mode === 'stopped' ? 'Arrêtée' : `${boot.dashboard.watcher.watched_folders.length} dossier(s)`}
              </div>
              <div className="text-[11.5px]" style={{ color: 'var(--text-secondary)' }}>
                {boot.watcher.mode === 'watchdog' || boot.watcher.mode === 'polling' || boot.watcher.mode === 'watchdog_polling'
                  ? 'Événements fichiers en temps réel (repli automatique si besoin)'
                  : `Mode : ${boot.watcher.mode}`}
              </div>
            </div>
          </div>
        </Card>
        <Card>
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl" style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}>
              <Zap size={19} />
            </span>
            <div>
              <div className="text-[11.5px] uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Automatisations actives</div>
              <div className="text-[15px] font-semibold" style={{ color: 'var(--text-primary)' }}>
                {rules.filter((r) => r.enabled && r.trigger_type !== 'manual').length} règle(s)
              </div>
              <div className="text-[11.5px]" style={{ color: 'var(--text-secondary)' }}>
                {scheduled.length} planifiée(s) · {rules.filter((r) => r.enabled && r.trigger_type === 'folder.watch').length} sur fichier
              </div>
            </div>
          </div>
        </Card>
        <Card>
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl" style={{ background: 'var(--warning-soft)', color: 'var(--warning)' }}>
              <Shield size={19} />
            </span>
            <div>
              <div className="text-[11.5px] uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>File d'attente locale</div>
              <div className="text-[15px] font-semibold" style={{ color: 'var(--text-primary)' }}>
                {queueResult} tâche(s) à confirmer
              </div>
              <div className="text-[11.5px]" style={{ color: 'var(--text-secondary)' }}>
                File traitée toutes les secondes, même hors ligne
              </div>
            </div>
          </div>
        </Card>
      </div>

      {boot.config.auto_organize && (
        <Alert tone="warning" title="Organisation automatique activée">
          Chaque nouveau fichier détecté déclenche un classement du dossier concerné. Une confirmation peut être demandée selon vos permissions. Vous pouvez désactiver cette option dans Paramètres.
        </Alert>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div className="xl:col-span-8 space-y-4">
          <Card>
            <CardTitle
              title="Automatisations déclenchées"
              subtitle="Sur nouveau fichier ou selon une planification cron locale."
              icon={Zap}
              action={<Button size="sm" icon={Plus} onClick={() => navigate('workflows')}>Nouveau workflow</Button>}
            />
            {autoRules.length === 0 ? (
              <EmptyState
                icon={Zap}
                title="Aucune automatisation définie"
                description="Créez une règle sur nouveau fichier ou planifiée pour laisser NEMESIS travailler en arrière-plan."
                action={<Button variant="primary" icon={Plus} onClick={() => navigate('workflows')}>Créer un workflow</Button>}
              />
            ) : (
              <div className="space-y-2.5">
                {autoRules.map((rule) => (
                  <div
                    key={rule.id}
                    className="flex flex-col sm:flex-row sm:items-center gap-3 rounded-xl px-3.5 py-3"
                    style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}
                  >
                    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg" style={{ background: 'var(--bg-surface)', color: 'var(--accent)' }}>
                      {rule.trigger_type === 'schedule.cron' ? <CalendarClock size={17} /> : <FolderOpen size={17} />}
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-[13.5px] font-semibold" style={{ color: 'var(--text-primary)' }}>{rule.name}</span>
                        <Badge tone={rule.enabled ? 'success' : 'neutral'}>{rule.enabled ? 'Active' : 'Désactivée'}</Badge>
                        {rule.policy === 'auto' && <Badge tone="warning">Auto</Badge>}
                      </div>
                      <div className="text-[11.5px] mt-0.5" style={{ color: 'var(--text-secondary)' }}>
                        {triggerLabel(rule.trigger_type, rule.trigger)} → {actionSummary(rule)}
                      </div>
                      {rule.trigger_type === 'schedule.cron' && rule.enabled && (
                        <div className="text-[11px] mt-1 flex items-center gap-1.5" style={{ color: 'var(--text-muted)' }}>
                          <Clock size={12} />
                          {rule.next_run_at ? `Prochaine exécution : ${formatDateTime(rule.next_run_at)}` : 'Planification en cours de calcul'}
                          {rule.last_run_at ? ` · Dernière : ${relativeTime(rule.last_run_at)}` : ''}
                        </div>
                      )}
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <Toggle checked={rule.enabled} onChange={(value) => void toggle(rule, value)} disabled={busy === rule.id} label={`Activer ${rule.name}`} />
                      <Button size="sm" icon={Play} loading={busy === rule.id} onClick={() => void runNow(rule)}>Exécuter</Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>

          <Card>
            <CardTitle
              title="Actions manuelles"
              subtitle="Règles que vous déclenchez vous-même depuis cette page ou la liste des règles."
              icon={Hand}
              action={<Button size="sm" variant="ghost" icon={ListChecks} onClick={() => navigate('rules')}>Gérer les règles</Button>}
            />
            {manualRules.length === 0 ? (
              <div className="hint">Aucune règle manuelle. Toutes vos règles se déclenchent automatiquement ou depuis la page Gestion des règles.</div>
            ) : (
              <div className="space-y-2">
                {manualRules.map((rule) => (
                  <div key={rule.id} className="flex items-center gap-3 rounded-xl px-3.5 py-2.5" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                    <Hand size={16} style={{ color: 'var(--accent)' }} className="shrink-0" />
                    <div className="min-w-0 flex-1">
                      <div className="text-[13px] font-medium truncate" style={{ color: 'var(--text-primary)' }}>{rule.name}</div>
                      <div className="text-[11.5px] truncate" style={{ color: 'var(--text-secondary)' }}>{actionSummary(rule)}</div>
                    </div>
                    <Button size="sm" icon={Play} loading={busy === rule.id} onClick={() => void runNow(rule)}>Exécuter</Button>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>

        <div className="xl:col-span-4 space-y-4">
          <Card>
            <CardTitle title="Planificateur local" subtitle="Aucun serveur, aucun compte : le cron tourne dans NEMESIS." icon={CalendarClock} />
            {scheduled.length === 0 ? (
              <div className="hint">
                Aucune règle planifiée active. Exemple : « 0 9 * * 1-5 » pour lancer une règle chaque matin en semaine à 9h.
              </div>
            ) : (
              <div className="space-y-2.5">
                {scheduled.map((rule) => (
                  <div key={rule.id} className="rounded-xl px-3 py-2.5" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                    <div className="text-[12.5px] font-semibold" style={{ color: 'var(--text-primary)' }}>{rule.name}</div>
                    <div className="font-mono-code text-[11px] mt-0.5" style={{ color: 'var(--accent)' }}>
                      {String(rule.trigger.cron ?? '')} · {String(rule.trigger.timezone ?? 'UTC')}
                    </div>
                    <div className="text-[11px] mt-1" style={{ color: 'var(--text-secondary)' }}>
                      Prochaine : {formatDateTime(rule.next_run_at)}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>

          <Card>
            <CardTitle title="Dernières exécutions" subtitle="Journal des règles lancées automatiquement ou manuellement." icon={History} />
            {boot.dashboard.recent_runs.length === 0 ? (
              <div className="hint">Aucune exécution pour le moment.</div>
            ) : (
              <div className="space-y-2.5">
                {boot.dashboard.recent_runs.map((run) => (
                  <div key={run.id} className="flex items-start gap-2.5">
                    <span
                      className="mt-1.5 h-2 w-2 rounded-full shrink-0"
                      style={{
                        background:
                          run.status === 'completed'
                            ? 'var(--success)'
                            : run.status === 'pending_confirmation'
                              ? 'var(--warning)'
                              : run.status === 'skipped'
                                ? 'var(--text-muted)'
                                : 'var(--danger)',
                      }}
                    />
                    <div className="min-w-0 flex-1">
                      <div className="text-[12.5px] leading-snug" style={{ color: 'var(--text-primary)' }}>{run.message || run.rule_id}</div>
                      <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                        {statusLabel(run.status)} · {relativeTime(run.finished_at || run.started_at)}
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
