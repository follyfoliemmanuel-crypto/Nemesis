export type ThemeMode = 'dark' | 'light'
export type PermissionMode = 'allowed' | 'confirm' | 'denied'
export type PageId =
  | 'home'
  | 'overview'
  | 'assistant'
  | 'files'
  | 'automations'
  | 'workflows'
  | 'rules'
  | 'permissions'
  | 'activity'
  | 'ai'
  | 'settings'
  | 'services'

/** Informations d'application exposées à NEMESIS USER (assainies par le pont). */
export interface AppInfo {
  name: string
  version: string
  data_dir: string
  platform: string
}

export interface NetworkStatus {
  online: boolean
  checked_at?: number | null
  mode: 'local' | 'connected'
}

/** Préférences IA personnelles du profil : jamais de fournisseur, modèle, URL ou clé. */
export interface AiConfig {
  consent_acknowledged: boolean
  memory_enabled: boolean
}

export interface AppConfig {
  version: number
  assistant_name: string
  onboarding_completed: boolean
  theme: ThemeMode
  watched_folders: string[]
  categories?: Record<string, string[]>
  clean_names: boolean
  detect_duplicates: boolean
  dry_run_default: boolean
  auto_organize: boolean
  ignored_extensions?: string[]
  ignored_prefixes?: string[]
  autostart: boolean
  watcher_events?: string[]
  ai: AiConfig
}

export interface ActivityLog {
  id: number
  level: string
  event_type: string
  message: string
  details: Record<string, unknown>
  synced: number
  created_at: string
}

export interface RuleRun {
  id: number
  rule_id: string
  trigger: string
  status: string
  message: string
  details: Record<string, unknown>
  started_at: string
  finished_at: string | null
}

export interface Rule {
  id: string
  name: string
  description: string
  trigger_type: 'manual' | 'folder.watch' | 'schedule.cron'
  trigger: Record<string, unknown>
  conditions: Record<string, unknown>
  action_type: string
  action: Record<string, unknown>
  scope: { folders?: string[] }
  policy: 'inherit' | 'auto'
  enabled: boolean
  last_run_at: string | null
  next_run_at: string | null
  created_at: string
  updated_at: string
  last_run?: RuleRun | null
  runs?: RuleRun[]
}

export type RuleDraft = Omit<Rule, 'id' | 'last_run_at' | 'next_run_at' | 'created_at' | 'updated_at' | 'last_run' | 'runs'>

export interface PermissionRow {
  capability: string
  mode: PermissionMode
  scopes: string[]
  updated_at: string | null
  label: string
  description: string
  default: PermissionMode
  implemented: boolean
  /** Limite fixée par l'administrateur, ou null s'il n'en a pas fixé. */
  ceiling: PermissionMode | null
  effective_mode: PermissionMode
  /** Autorisé ou refusé seulement : « Demander » n'existe pas pour cette permission. */
  on_off: boolean
}

export interface PermissionEvent {
  id: number
  capability: string
  action: string
  outcome: string
  details: Record<string, unknown>
  created_at: string
  label?: string
}

export interface Confirmation {
  id: string
  kind: string
  capability: string
  title: string
  description: string
  payload: {
    action?: string
    details?: { action?: string; payload?: Record<string, unknown> }
    payload?: Record<string, unknown>
    [key: string]: unknown
  }
  status: string
  created_at: string
  resolved_at: string | null
}

export interface Batch {
  batch_id: string
  total: number
  active: number
  created_at: string
}

export interface ActivityPayload {
  logs: ActivityLog[]
  permission_events: PermissionEvent[]
  rule_runs: RuleRun[]
  batches: Batch[]
  confirmations: Confirmation[]
}

export interface AiHistoryItem {
  role: 'user' | 'assistant' | string
  content: string
  created_at?: string
}

/** Statut IA assaini : aucune clé, aucun modèle, aucune URL, aucun fournisseur configurable. */
export interface AiStatus {
  provider: string
  provider_label: string
  available: boolean
  reason: string | null
  message: string
  external: boolean
  consent_acknowledged: boolean
  needs_consent: boolean
  memory_enabled: boolean
  disclosure: string
  permission_mode: PermissionMode
  network: NetworkStatus
  history: AiHistoryItem[]
}

/** État des services exposé à NEMESIS USER (lecture seule, aucune configuration). */
export interface UserServicesStatus {
  cloud: { available: boolean; online: boolean }
  ai: {
    available: boolean
    external: boolean
    provider_label: string | null
    reason: string | null
    message: string | null
  }
  network: NetworkStatus
  update: { enabled: boolean; update_available: boolean; latest_version: string | null; installable: boolean; updated_from: string | null }
  app: { name: string | null; version: string | null }
}

export interface DashboardData {
  assistant_name: string
  today_events: number
  total_events: number
  tasks: {
    total: number
    completed: number
    failed: number
    rejected: number
    pending_confirmation: number
  }
  rules: {
    total: number
    active: number
    folder_watch: number
    scheduled: number
    manual: number
  }
  files: { active_moves: number; batches: number }
  permissions: { allowed: number; confirm: number; denied: number }
  confirmations_pending: number
  activity_series: Array<{ day: string; count: number }>
  recent_activity: ActivityLog[]
  recent_runs: RuleRun[]
  network: NetworkStatus
  watcher: { mode: string; watched_folders: string[] }
  ai: { provider: string | null; provider_label: string | null; available: boolean }
  cloud: { available: boolean; online: boolean }
}

export interface NotificationsStatus {
  state: 'ask' | 'on' | 'off'
  blocked_by_windows: boolean
}

export interface Bootstrap {
  app: AppInfo
  onboarding_completed: boolean
  config: AppConfig
  network: NetworkStatus
  autostart_enabled: boolean
  notifications: NotificationsStatus
  watcher: { mode: string; watched_folders: string[]; last_error: string | null }
  dashboard: DashboardData
  permissions: PermissionRow[]
  rules: Rule[]
  confirmations: Confirmation[]
  ai: AiStatus
  services: UserServicesStatus
  activity: ActivityPayload
}

export interface AssistantPlan {
  status: 'ready' | 'info' | 'needs_folder' | 'needs_choice' | 'blocked' | 'unsupported' | 'unknown'
  title: string
  message: string
  plan_id: string | null
  kind: 'sort' | 'undo' | 'rule' | 'scan' | null
  steps: string[]
  files: Array<{ name: string; destination: string; duplicate: boolean }>
  total: number
  folder: string | null
  folders: string[]
  details: { categories?: Record<string, number>; errors?: string[] }
}

export interface AssistantRun {
  ok: boolean
  kind: 'sort' | 'undo' | 'rule'
  message: string
  undoable: boolean
}

export interface TaskEnvelope {
  task_id: string
  status: string
  deduplicated?: boolean
  result: Record<string, unknown>
}

export interface AboutInfo {
  app: AppInfo
  autostart_enabled: boolean
  license: string
}

export interface OzToast {
  id: number
  type: 'success' | 'error' | 'info' | 'warning'
  message: string
}
