export type PermissionMode = 'allowed' | 'confirm' | 'denied'

export interface AdminUser {
  id: string
  username: string
  display_name?: string
  role: string
  totp_enabled: boolean
  recovery_codes_remaining: number
  created_at?: string
  updated_at?: string
  last_login_at?: string | null
}

export interface AdminSession {
  created_at: number
  last_seen_at: number
  authenticated_at: number
  reauthenticated_at: number
  idle_expires_at: number
  absolute_expires_at: number
  reauth_required_after: number
}

export interface SessionStatus {
  ok?: boolean
  authenticated: boolean
  owner_configured?: boolean
  requires_enrollment?: boolean
  user?: AdminUser
  session?: AdminSession
  reauth_window_seconds?: number
  reauth_required?: boolean
}

export interface EnrollmentStatus {
  ok?: boolean
  owner_configured: boolean
  requires_enrollment: boolean
  authenticated: boolean
}

export interface EnrollmentBundle {
  ok?: boolean
  user: AdminUser
  totp_secret: string
  totp_uri: string
  totp_algorithm?: string
  totp_digits?: number
  totp_period?: number
  recovery_codes: string[]
  requires_enrollment?: boolean
  sessions_revoked?: number
}

export interface RuntimeInfo {
  ok?: boolean
  app: string
  version: string
  capabilities: Record<string, { label: string; description: string }>
  sensitive_capabilities: string[]
  owner_configured: boolean
}

export interface LocalProfile {
  id: string
  display_name: string
  default: boolean
  db_exists?: boolean
  db_size_bytes?: number
}

export interface CapabilityInfo {
  id: string
  label: string
  description: string
  default: PermissionMode
  locked: boolean
}

export interface ProfilePermission {
  capability: string
  label: string
  description: string
  default: PermissionMode
  local_mode: PermissionMode
  scopes: string[]
  updated_at: string | null
  ceiling: PermissionMode | null
  effective_mode: PermissionMode
  locked: boolean
  /** Autorisé ou refusé seulement : « Demander » n'existe pas pour cette permission. */
  on_off: boolean
}

export interface ProviderAdminInfo {
  id: string
  label: string
  description: string
  external: boolean
  needs_key: boolean
  enabled: boolean
  model: string
  models: string[]
  default_model: string
  base_url: string
  timeout_seconds: number
  has_key: boolean
}

export interface AIAdminStatus {
  default_provider: string
  default_provider_label: string
  providers: ProviderAdminInfo[]
  quotas: { global_daily: number; per_profile_daily: number }
  active: {
    provider: string
    provider_label: string
    external: boolean
    ready: boolean
    reason: string | null
  }
  disclosure: string
}

export interface AIMetrics {
  generated_at: string
  today: {
    total: number
    errors: number
    by_provider: Record<string, number>
    by_profile: Record<string, number>
  }
  providers: Record<string, { total?: number; errors?: number; [key: string]: unknown }>
  recent_errors: Array<Record<string, unknown>>
  days: Record<string, { total?: number; errors?: number; by_provider?: Record<string, number>; by_profile?: Record<string, number> }>
}

export interface ServicesAdmin {
  cloud_enabled: boolean
  hub_url: string
  agent_id: string
  check_updates: boolean
  update_repo: string
  cloud_consent: boolean
}

export interface ServicesStatusResponse {
  ok: boolean
  services: ServicesAdmin
  secrets: { cloud_token_saved: boolean; cloud_hmac_saved: boolean }
}

export interface SecretItem {
  name: string
  category: string
  has_value: boolean
}

export interface ModuleInfo {
  id: string
  name: string
  status?: string
  description: string
  applied?: boolean
}

export interface ExtensionRecord {
  id: string
  name: string
  version: string
  description?: string
  enabled: boolean
  permissions: string[]
  signed?: boolean
}

export interface AuditEntry {
  id: number
  actor_username?: string | null
  action: string
  target?: string
  result?: string
  created_at?: string
  details?: Record<string, unknown>
}

export interface TechnicalLogs {
  ok: boolean
  source: string
  files: string[]
  lines: string[]
}

export interface MetricsOverview {
  ok: boolean
  generated_at: string
  app: { name: string; version: string; python: string }
  runtime: {
    profiles: number
    profiles_with_db: number
    core_db_exists: boolean
    core_db_size_bytes: number
    owner_configured: boolean
    active_admin_sessions: number
  }
  ai: AIMetrics
}

export interface DatabaseStatus {
  ok: boolean
  core: { exists: boolean; size_bytes: number; integrity: { ok: boolean; result: string } }
  profiles: Array<{
    profile_id: string
    exists: boolean
    size_bytes: number
    integrity: { ok: boolean; result: string }
  }>
}

export interface DatabaseTable {
  table: string
  rows: number
  columns: string[]
}

export interface DatabaseRows {
  ok: boolean
  table: string
  columns: string[]
  rows: Array<Record<string, unknown>>
}

export interface GlobalSettings {
  default_profile?: string
  log_retention_days?: number
  auto_update_check?: boolean
}

export interface GlobalSettingsResponse {
  ok: boolean
  settings: GlobalSettings
  config_version?: number
}

export interface UpdateInfo {
  current_version?: string
  latest_version?: string
  update_available?: boolean
  release?: { published_at?: string; notes?: string; html_url?: string } | null
  installer?: { name: string; size: number; url?: string } | null
  checksums?: Record<string, string>
  [key: string]: unknown
}

export interface UpdatesStatus {
  ok: boolean
  current_version: string
  check_updates: boolean
  update_repo: string
  latest: UpdateInfo | null
}
