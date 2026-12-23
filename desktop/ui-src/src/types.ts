export type ThemeMode = 'dark' | 'light'
export type PermissionMode = 'allowed' | 'confirm' | 'denied'
export type PageId =
  | 'dashboard'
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

export interface AppInfo {
  name: string
  version: string
  data_dir: string
  config_path: string
  db_path: string
  platform: string
  debug: boolean
}

export interface NetworkStatus {
  online: boolean
  checked_at: number | null
  mode: 'local' | 'connected'
}

export interface AiConfig {
  provider: string
  model: string
  ollama_url: string
  consent_acknowledged: boolean
  memory_enabled: boolean
}

export interface AppConfig {
  version: number
  assistant_name: string
  onboarding_completed: boolean
  theme: ThemeMode
  watched_folders: string[]
  categories: Record<string, string[]>
  clean_names: boolean
  detect_duplicates: boolean
  dry_run_default: boolean
  auto_organize: boolean
  ignored_extensions: string[]
  ignored_prefixes: string[]
  autostart: boolean
  ai: AiConfig
  services: {
    network_access: boolean
    cloud_enabled: boolean
    hub_url: string
    agent_id?: string
    check_updates: boolean
    update_repo: string
  }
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

export interface AiProviderInfo {
  id: string
  label: string
  description: string
  external: boolean
  needs_key: boolean
  default_model: string
}

export interface AiStatus {
  provider: string
  provider_label: string
  model: string
  ollama_url: string
  has_key: boolean
  consent_acknowledged: boolean
  memory_enabled: boolean
  available: boolean
  external: boolean
  needs_key: boolean
  disclosure: string
  providers: AiProviderInfo[]
  permission_mode: PermissionMode
  network: NetworkStatus
  history: Array<{ id: number; role: string; content: string; provider: string; created_at: string }>
}

export interface CloudStatus {
  cloud_enabled: boolean
  hub_url: string
  agent_id: string
  configured: boolean
  has_token: boolean
  has_hmac: boolean
  network_permission: PermissionMode
  network: NetworkStatus
  last_sync_at: number | null
  last_error: string | null
  last_auth_error: string | null
  check_updates: boolean
  update_repo: string
  disclosure: string
}

export interface UpdateInfo {
  enabled?: boolean
  repo?: string
  current_version?: string
  latest?: {
    current_version: string
    latest_version: string
    update_available: boolean
    release: {
      repo: string
      tag: string
      name: string
      notes: string
      published_at: string
      html_url: string
      assets: Array<{ name: string; size: number; url: string }>
    }
    installer: { name: string; size: number; url: string } | null
    checksums_asset_name: string | null
    checksums: Record<string, string>
  } | null
}

export interface ServicesStatus {
  cloud: CloudStatus
  ai: AiStatus
  network: NetworkStatus
  update: UpdateInfo
  app: AppInfo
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
  ai: { provider: string; provider_label: string; available: boolean }
  cloud: { enabled: boolean; configured: boolean; online: boolean }
}

export interface Bootstrap {
  app: AppInfo
  onboarding_completed: boolean
  config: AppConfig
  network: NetworkStatus
  autostart_enabled: boolean
  watcher: { mode: string; watched_folders: string[]; last_error: string | null }
  dashboard: DashboardData
  permissions: PermissionRow[]
  rules: Rule[]
  confirmations: Confirmation[]
  ai: AiStatus
  services: CloudStatus
  activity: ActivityPayload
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
  paths: Record<string, string>
}

export interface OzToast {
  id: number
  type: 'success' | 'error' | 'info' | 'warning'
  message: string
}
