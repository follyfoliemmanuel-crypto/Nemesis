export type ThemeMode = 'dark' | 'light'

export type NavTab =
  | 'dashboard'
  | 'automations'
  | 'workflows'
  | 'activity'
  | 'ai'
  | 'settings'

export type ConnectionState = 'online' | 'offline' | 'checking'

export interface SystemHealth {
  cloud: ConnectionState
  agent: ConnectionState
  cloudLatencyMs: number | null
  lastCheckedAt: string | null
  hubUrl: string
}

export interface NavItemConfig {
  id: NavTab
  label: string
  description: string
  stageLabel?: string
}

export interface AuthUser {
  email: string
  role: string
}

export interface ActivityLogEntry {
  id: number
  source: 'cloud' | 'agent'
  agent_id: string | null
  level: string
  event_type: string
  message: string
  details_json?: string
  created_at: string
}

export interface AgentRecord {
  agent_id: string
  name: string
  online: boolean
  last_seen_at: string | null
  version: string | null
  watched_folders: number
  revoked_at: string | null
  own_keys: boolean
  pending_tasks: number
}

export interface AgentKeys {
  agent_id: string
  token: string
  hmac_secret: string
}

export interface TaskRecord {
  task_id: string
  idempotency_key: string
  agent_id: string
  action: string
  payload_json: string
  status: 'pending_agent' | 'pending_confirmation' | 'completed' | 'failed' | 'rejected'
  result_json: string | null
  created_at: string
  completed_at: string | null
}

export interface DashboardSummary {
  automations: {
    total: number
    active: number
    paused: number
  }
  tasks: {
    executed: number
    completed: number
    pendingAgent: number
    successRate: number
  }
  connections: {
    cloudOnline: boolean
    agentOnline: boolean
    lastAgentSeen: string | null
  }
  recentActivity: ActivityLogEntry[]
  activitySeries: Array<{ day: string; count: number }>
}

export interface AutomationRecord {
  id: string
  name: string
  description: string
  target: 'agent' | 'cloud'
  action: string
  payload_json: string
  cron_expr: string | null
  enabled: number
  agent_id: string | null
  last_run_at: string | null
  created_at: string
}

export interface AiStatus {
  geminiConfigured: boolean
  groqConfigured: boolean
}

export interface WorkflowStep {
  type: 'trigger' | 'condition' | 'action' | 'result'
  label: string
  detail: string
}

export interface AiWorkflowProposal {
  name: string
  description: string
  target: 'agent' | 'cloud'
  action: string
  payload?: Record<string, unknown>
  cron_expr?: string | null
  steps?: WorkflowStep[]
}
