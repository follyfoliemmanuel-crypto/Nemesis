export function formatDateTime(value: string | number | null | undefined): string {
  if (!value) return '—'
  const date = typeof value === 'number' ? new Date(value * 1000) : new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('fr-FR', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function formatTime(value: string | number | null | undefined): string {
  if (!value) return '—'
  const date = typeof value === 'number' ? new Date(value * 1000) : new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
}

export function relativeTime(value: string | number | null | undefined): string {
  if (!value) return '—'
  const date = typeof value === 'number' ? new Date(value * 1000) : new Date(value)
  const diff = Date.now() - date.getTime()
  if (Number.isNaN(diff)) return '—'
  const minutes = Math.floor(diff / 60000)
  if (minutes < 1) return "à l'instant"
  if (minutes < 60) return `il y a ${minutes} min`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `il y a ${hours} h`
  const days = Math.floor(hours / 24)
  if (days < 7) return `il y a ${days} j`
  return formatDateTime(value)
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 o'
  const units = ['o', 'Ko', 'Mo', 'Go']
  const index = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)))
  return `${(bytes / Math.pow(1024, index)).toFixed(index === 0 ? 0 : 1)} ${units[index]}`
}

export function dayLabel(isoDay: string): string {
  const date = new Date(`${isoDay}T12:00:00`)
  return date.toLocaleDateString('fr-FR', { weekday: 'short' }).replace('.', '')
}

export function statusLabel(status: string): string {
  switch (status) {
    case 'completed':
      return 'Terminée'
    case 'failed':
      return 'Échec'
    case 'rejected':
      return 'Refusée'
    case 'pending_confirmation':
      return 'À confirmer'
    case 'skipped':
      return 'Ignorée'
    case 'manual':
      return 'Manuel'
    case 'folder.watch':
      return 'Nouveau fichier'
    case 'schedule.cron':
      return 'Planifiée'
    default:
      return status
  }
}

export function levelTone(level: string): 'success' | 'warning' | 'danger' | 'neutral' | 'info' {
  switch (level.toUpperCase()) {
    case 'INFO':
      return 'info'
    case 'WARNING':
      return 'warning'
    case 'ERROR':
      return 'danger'
    default:
      return 'neutral'
  }
}

const EVENT_NAMES: Record<string, string> = { created: 'ajouté', moved: 'déplacé', modified: 'modifié' }

export function eventNames(events: string[]): string {
  return events.map((event) => EVENT_NAMES[event] ?? event).join(', ')
}

const DAYS = ['dimanche', 'lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche']

/** Traduit les horaires courants en français. Les autres restent affichés tels quels. */
export function scheduleText(cron: string): string {
  const parts = cron.trim().split(/\s+/)
  if (parts.length !== 5) return cron
  const [minute, hour, day, month, weekday] = parts
  if (day !== '*' || month !== '*') return cron
  if (hour === '*' && weekday === '*') {
    if (minute === '*') return 'toutes les minutes'
    const step = /^\*\/(\d+)$/.exec(minute)
    // 7 ou 25 ne divisent pas l'heure : l'intervalle ne serait pas régulier.
    if (step && Number(step[1]) > 1 && 60 % Number(step[1]) === 0) return `toutes les ${step[1]} minutes`
  }
  if (!/^\d{1,2}$/.test(minute) || !/^\d{1,2}$/.test(hour) || Number(minute) > 59 || Number(hour) > 23) return cron
  const time = `à ${Number(hour)} h ${minute.padStart(2, '0')}`
  if (weekday === '*') return `chaque jour ${time}`
  if (weekday === '1-5') return `du lundi au vendredi ${time}`
  if (/^[0-7]$/.test(weekday)) return `chaque ${DAYS[Number(weekday)]} ${time}`
  return cron
}

export function triggerLabel(type: string, trigger: Record<string, unknown> = {}): string {
  if (type === 'folder.watch') {
    const events = Array.isArray(trigger.events) ? (trigger.events as string[]) : ['created', 'moved']
    return `Fichier ${eventNames(events)}`
  }
  if (type === 'schedule.cron') {
    return `Planifiée : ${scheduleText(String(trigger.cron ?? '* * * * *'))} (${String(trigger.timezone ?? 'UTC')})`
  }
  return 'Manuel uniquement'
}

export function actionLabel(type: string): string {
  switch (type) {
    case 'organize':
      return 'Classer / organiser'
    case 'move':
      return 'Déplacer vers un dossier'
    case 'rename':
      return 'Renommer'
    case 'process_pdf':
      return 'Analyser un PDF'
    case 'process_excel':
      return 'Analyser un Excel'
    case 'scan_folder':
      return 'Scanner un dossier'
    case 'notify':
      return 'Notification NEMESIS'
    case 'undo_last':
      return 'Annuler le dernier lot'
    default:
      return type
  }
}

export function actionSummary(rule: { action_type: string; action: Record<string, unknown> }): string {
  const action = rule.action || {}
  switch (rule.action_type) {
    case 'organize':
      return action.destination_folder ? `Classer vers ${String(action.destination_folder)}` : 'Classer par catégorie'
    case 'move':
      return `Déplacer vers ${String(action.destination_folder ?? '—')}`
    case 'rename':
      return action.new_name ? `Renommer en ${String(action.new_name)}` : action.pattern ? `Motif ${String(action.pattern)}` : 'Nettoyer le nom'
    case 'process_pdf':
      return `Extraire ${String(action.max_pages ?? 10)} page(s)`
    case 'process_excel':
      return `Analyser ${String(action.sample_rows ?? 5)} ligne(s)`;
    case 'scan_folder':
      return action.folder ? `Scanner ${String(action.folder)}` : 'Scanner le dossier surveillé'
    case 'notify':
      return String(action.message ?? 'Notification')
    case 'undo_last':
      return 'Annuler le dernier lot'
    default:
      return rule.action_type
  }
}

export function conditionSummary(conditions: Record<string, unknown>): string[] {
  const out: string[] = []
  if (Array.isArray(conditions.extensions) && conditions.extensions.length) {
    out.push(`Extensions : ${(conditions.extensions as string[]).join(', ')}`)
  }
  if (conditions.name_contains) out.push(`Nom contient « ${String(conditions.name_contains)} »`)
  if (conditions.name_regex) out.push(`Nom correspond à /${String(conditions.name_regex)}/`)
  if (conditions.min_size_bytes) out.push(`Taille ≥ ${formatBytes(Number(conditions.min_size_bytes))}`)
  if (conditions.max_size_bytes) out.push(`Taille ≤ ${formatBytes(Number(conditions.max_size_bytes))}`)
  if (conditions.older_than_minutes) out.push(`Âge ≥ ${String(conditions.older_than_minutes)} min`)
  if (conditions.source_folder) out.push(`Dossier : ${String(conditions.source_folder)}`)
  if (conditions.only_duplicates) out.push('Doublons uniquement')
  return out
}

export function networkModeLabel(network: { online: boolean } | undefined): string {
  return network?.online ? 'Connecté' : 'Local'
}

export function lastPathPart(path: string): string {
  const parts = path.replace(/[\\/]+$/, '').split(/[\\/]/)
  return parts[parts.length - 1] || path
}
