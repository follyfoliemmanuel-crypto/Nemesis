import type {
  ActivityLogEntry,
  AgentKeys,
  AgentRecord,
  AiStatus,
  AiWorkflowProposal,
  AuthUser,
  AutomationRecord,
  DashboardSummary,
  TaskRecord,
} from '../types/nemesis'

export const HUB_URL_STORAGE_KEY = 'nemesis_hub_url'
export const AUTH_TOKEN_STORAGE_KEY = 'nemesis_auth_token'
export const AUTH_USER_STORAGE_KEY = 'nemesis_auth_user'
export const DEFAULT_HUB_URL =
  import.meta.env.VITE_HUB_URL || 'http://localhost:8787'

export function getHubUrl(): string {
  return (localStorage.getItem(HUB_URL_STORAGE_KEY) || DEFAULT_HUB_URL).replace(/\/+$/, '')
}

export function getAuthToken(): string | null {
  return localStorage.getItem(AUTH_TOKEN_STORAGE_KEY)
}

export function getStoredUser(): AuthUser | null {
  const raw = localStorage.getItem(AUTH_USER_STORAGE_KEY)
  if (!raw) return null
  try {
    return JSON.parse(raw) as AuthUser
  } catch {
    return null
  }
}

export function clearAuthSession(): void {
  localStorage.removeItem(AUTH_TOKEN_STORAGE_KEY)
  localStorage.removeItem(AUTH_USER_STORAGE_KEY)
}

async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getAuthToken()
  const headers = new Headers(init.headers)
  if (!headers.has('Content-Type') && init.body) {
    headers.set('Content-Type', 'application/json')
  }
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }

  const res = await fetch(`${getHubUrl()}${path}`, { ...init, headers })
  if (res.status === 401) {
    clearAuthSession()
    throw new Error('SESSION_EXPIRED')
  }
  if (!res.ok) {
    const errBody = (await res.json().catch(() => null)) as { error?: string } | null
    throw new Error(errBody?.error || `Erreur HTTP ${res.status}`)
  }
  return (await res.json()) as T
}

export async function login(email: string, password: string): Promise<AuthUser> {
  const data = await apiRequest<{ token: string; user: AuthUser }>('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  })
  localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, data.token)
  localStorage.setItem(AUTH_USER_STORAGE_KEY, JSON.stringify(data.user))
  return data.user
}

export async function fetchDashboardSummary(): Promise<DashboardSummary> {
  return apiRequest<DashboardSummary>('/api/dashboard/summary')
}

export async function fetchActivity(
  statusFilter = 'all'
): Promise<{ tasks: TaskRecord[]; logs: ActivityLogEntry[] }> {
  const qs = statusFilter !== 'all' ? `?status=${encodeURIComponent(statusFilter)}` : ''
  return apiRequest<{ tasks: TaskRecord[]; logs: ActivityLogEntry[] }>(`/api/activity${qs}`)
}

export async function dispatchTask(
  action: 'ping' | 'scan_folder' | 'sort_downloads' | 'undo_batch' | 'process_pdf' | 'process_excel',
  payload: Record<string, unknown> = {},
  agentId?: string
): Promise<{ ok: boolean; task_id: string; status: string }> {
  return apiRequest<{ ok: boolean; task_id: string; status: string }>('/api/tasks/dispatch', {
    method: 'POST',
    body: JSON.stringify({ action, payload, agent_id: agentId || undefined }),
  })
}

export async function fetchAgents(): Promise<AgentRecord[]> {
  return (await apiRequest<{ agents: AgentRecord[] }>('/api/agents')).agents
}

export async function createAgent(name: string): Promise<AgentKeys> {
  return apiRequest<AgentKeys>('/api/agents', { method: 'POST', body: JSON.stringify({ name }) })
}

export async function renewAgentKeys(id: string): Promise<AgentKeys> {
  return apiRequest<AgentKeys>(`/api/agents/${encodeURIComponent(id)}/keys`, { method: 'POST' })
}

export async function revokeAgent(id: string): Promise<void> {
  await apiRequest(`/api/agents/${encodeURIComponent(id)}/revoke`, { method: 'POST' })
}

export async function setAutomationAgent(id: string, agentId: string): Promise<void> {
  await apiRequest(`/api/automations/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: JSON.stringify({ agent_id: agentId || null }),
  })
}

export async function exportCloudBackup(): Promise<Record<string, unknown>> {
  return apiRequest<Record<string, unknown>>('/api/backup/export')
}

export async function fetchAutomations(): Promise<AutomationRecord[]> {
  const data = await apiRequest<{ automations: AutomationRecord[] }>('/api/automations')
  return data.automations
}

export async function createAutomation(input: {
  name: string
  description: string
  target: 'agent' | 'cloud'
  action: string
  payload: Record<string, unknown>
  cron_expr?: string | null
}): Promise<{ ok: boolean; id: string }> {
  return apiRequest<{ ok: boolean; id: string }>('/api/automations', {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export async function toggleAutomation(id: string, enabled: boolean): Promise<void> {
  await apiRequest(`/api/automations/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: JSON.stringify({ enabled }),
  })
}

export async function runAutomation(id: string): Promise<{ ok: boolean; task_id?: string }> {
  return apiRequest<{ ok: boolean; task_id?: string }>(
    `/api/automations/${encodeURIComponent(id)}/run`,
    { method: 'POST' }
  )
}

export async function deleteAutomation(id: string): Promise<void> {
  await apiRequest(`/api/automations/${encodeURIComponent(id)}`, {
    method: 'DELETE',
  })
}

export async function fetchAiStatus(): Promise<AiStatus> {
  return apiRequest<AiStatus>('/api/ai/status')
}

export async function generateWorkflowWithAi(input: {
  provider: 'gemini' | 'groq'
  model: string
  systemPrompt: string
  userPrompt: string
}): Promise<AiWorkflowProposal> {
  const data = await apiRequest<{ proposal: AiWorkflowProposal }>('/api/ai/generate-workflow', {
    method: 'POST',
    body: JSON.stringify(input),
  })
  return data.proposal
}
