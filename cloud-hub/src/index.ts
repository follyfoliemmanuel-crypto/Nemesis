import { Hono, type MiddlewareHandler } from 'hono'
import { cors } from 'hono/cors'
import type { Env, JwtPayload } from './types'
import { signJwt, verifyJwt } from './crypto'
import { OWNER_ID, agentKeys, authenticateAgent, queueTask, randomHex, resolveTarget } from './agents'

type Variables = {
  user: JwtPayload
}

const ALLOWED_AGENT_ACTIONS = new Set([
  'ping',
  'scan_folder',
  'sort_downloads',
  'undo_batch',
  'process_pdf',
  'process_excel',
])

const app = new Hono<{ Bindings: Env; Variables: Variables }>()

app.use('/api/*', async (c, next) => {
  const allowedOrigin = c.env.ALLOWED_ORIGIN || 'http://localhost:5173'
  const middleware = cors({
    origin: (origin) => {
      if (!origin) return allowedOrigin
      if (origin === allowedOrigin || origin.startsWith('http://localhost:')) return origin
      return allowedOrigin
    },
    allowMethods: ['GET', 'POST', 'PATCH', 'DELETE', 'OPTIONS'],
    allowHeaders: ['Content-Type', 'Authorization', 'X-Agent-Id', 'X-Nemesis-Signature'],
  })
  return middleware(c, next)
})

function nowIso(): string {
  return new Date().toISOString()
}

function isOnline(lastSeen: string | null, ttlSeconds: number): boolean {
  if (!lastSeen) return false
  const diffMs = Date.now() - Date.parse(lastSeen)
  return diffMs >= 0 && diffMs <= ttlSeconds * 1000
}

/** État du PC vu le plus récemment (tous les PC, ou ceux d'un seul utilisateur). */
async function isAgentCurrentlyOnline(
  db: D1Database,
  ttlSeconds: number,
  ownerId?: string
): Promise<{ online: boolean; lastSeen: string | null }> {
  const query = ownerId
    ? db
        .prepare('SELECT MAX(last_seen_at) AS last_seen_at FROM agents WHERE revoked_at IS NULL AND owner_id = ?')
        .bind(ownerId)
    : db.prepare('SELECT MAX(last_seen_at) AS last_seen_at FROM agents')
  const lastSeen = (await query.first<{ last_seen_at: string | null }>())?.last_seen_at ?? null
  return { online: isOnline(lastSeen, ttlSeconds), lastSeen }
}

// ---------------------------------------------------------------------------
// 1. Santé publique (utilisée par l'interface pour vérifier le Hub)
// ---------------------------------------------------------------------------
app.get('/api/health', async (c) => {
  const ttl = Number(c.env.AGENT_ONLINE_TTL_SECONDS || 90)
  let agentStatus = { online: false, lastSeen: null as string | null }
  try {
    agentStatus = await isAgentCurrentlyOnline(c.env.DB, ttl)
  } catch {
    // Si la table n'est pas encore initialisée, on reste honnête sans crasher
  }

  return c.json({
    ok: true,
    service: 'nemesis-hub',
    agentOnline: agentStatus.online,
    lastAgentSeen: agentStatus.lastSeen,
    timestamp: nowIso(),
  })
})

// ---------------------------------------------------------------------------
// 2. Authentification utilisateur (JWT)
// ---------------------------------------------------------------------------
app.post('/api/auth/login', async (c) => {
  const body = await c.req.json<{ email?: string; password?: string }>().catch(() => null)
  if (!body?.email || !body?.password) {
    return c.json({ error: 'Email et mot de passe requis.' }, 400)
  }

  const adminEmail = c.env.ADMIN_EMAIL || 'admin@nemesis.local'
  const adminPassword = c.env.ADMIN_PASSWORD || ''

  if (!adminPassword || body.email.trim().toLowerCase() !== adminEmail.toLowerCase() || body.password !== adminPassword) {
    return c.json({ error: 'Identifiants invalides.' }, 401)
  }

  const token = await signJwt(
    { sub: OWNER_ID, email: adminEmail, role: 'owner' },
    c.env.JWT_SECRET
  )

  return c.json({
    token,
    user: { email: adminEmail, role: 'owner' },
  })
})

// Routes réservées à l'utilisateur connecté
const requireUser: MiddlewareHandler<{ Bindings: Env; Variables: Variables }> = async (c, next) => {
  const auth = c.req.header('Authorization') || ''
  const token = auth.startsWith('Bearer ') ? auth.slice(7) : ''
  const payload = await verifyJwt(token, c.env.JWT_SECRET)
  if (!payload) return c.json({ error: 'Non autorisé.' }, 401)
  c.set('user', payload)
  await next()
}
for (const path of [
  '/api/dashboard/*',
  '/api/activity*',
  '/api/tasks/*',
  '/api/automations*',
  '/api/agents',
  '/api/agents/*',
  '/api/ai/*',
  '/api/backup/*',
]) {
  app.use(path, requireUser)
}

// ---------------------------------------------------------------------------
// 3. Endpoints Agent Windows (Authentification Token + Signature HMAC-SHA256)
// ---------------------------------------------------------------------------
app.post('/api/agent/heartbeat', async (c) => {
  const agent = await authenticateAgent(c, await c.req.text())
  if (!agent.ok) return c.json({ error: agent.error }, agent.status)

  const { agentId, ownerId, data } = agent
  const now = nowIso()
  await c.env.DB.prepare(
    `INSERT INTO agents (agent_id, name, owner_id, last_seen_at, status, version, watched_folders, created_at)
     VALUES (?, ?, ?, ?, 'online', ?, ?, ?)
     ON CONFLICT(agent_id) DO UPDATE SET
       last_seen_at = excluded.last_seen_at,
       status = 'online',
       version = excluded.version,
       watched_folders = excluded.watched_folders`
  )
    .bind(agentId, agentId, ownerId, now, String(data.version || '0.5.0'), Number(data.watched_folders) || 0, now)
    .run()

  return c.json({ ok: true, received_at: now })
})

app.get('/api/agent/tasks/pending', async (c) => {
  const agent = await authenticateAgent(c, null)
  if (!agent.ok) return c.json({ error: agent.error }, agent.status)

  const { results } = await c.env.DB.prepare(
    `SELECT task_id, idempotency_key, action, payload_json
     FROM tasks
     WHERE agent_id = ? AND owner_id = ? AND status = 'pending_agent'
     ORDER BY created_at ASC
     LIMIT 20`
  )
    .bind(agent.agentId, agent.ownerId)
    .all<{ task_id: string; idempotency_key: string; action: string; payload_json: string }>()

  const tasks = results.map((r) => ({
    task_id: r.task_id,
    idempotency_key: r.idempotency_key,
    action: r.action,
    payload: JSON.parse(r.payload_json || '{}'),
  }))

  return c.json({ tasks })
})

app.post('/api/agent/tasks/:taskId/result', async (c) => {
  const agent = await authenticateAgent(c, await c.req.text())
  if (!agent.ok) return c.json({ error: agent.error }, agent.status)

  const taskId = c.req.param('taskId')
  const status = String(agent.data.status || 'completed')
  if (!/^[a-z_]{1,32}$/.test(status) || status === 'pending_agent') {
    return c.json({ error: 'État de tâche invalide.' }, 400)
  }

  const task = await c.env.DB.prepare(
    'SELECT status FROM tasks WHERE task_id = ? AND agent_id = ? AND owner_id = ?'
  )
    .bind(taskId, agent.agentId, agent.ownerId)
    .first<{ status: string }>()
  if (!task) return c.json({ error: 'Cette tâche n’appartient pas à ce PC.' }, 404)

  // Un renvoi après coupure ne doit pas réécrire une tâche déjà terminée.
  if (task.status === 'pending_agent' || task.status === 'pending_confirmation') {
    await c.env.DB.prepare(`UPDATE tasks SET status = ?, result_json = ?, completed_at = ? WHERE task_id = ?`)
      .bind(status, JSON.stringify(agent.data.result ?? {}), nowIso(), taskId)
      .run()
  }

  return c.json({ ok: true })
})

app.post('/api/agent/logs/batch', async (c) => {
  const agent = await authenticateAgent(c, await c.req.text())
  if (!agent.ok) return c.json({ error: agent.error }, agent.status)

  const logs = (Array.isArray(agent.data.logs) ? agent.data.logs : []) as Array<{
    level?: string
    event_type?: string
    message?: string
    details?: unknown
    created_at?: string
  }>

  for (const entry of logs) {
    await c.env.DB.prepare(
      `INSERT INTO activity_logs (source, owner_id, agent_id, level, event_type, message, details_json, created_at)
       VALUES ('agent', ?, ?, ?, ?, ?, ?, ?)`
    )
      .bind(
        agent.ownerId,
        agent.agentId,
        entry.level || 'INFO',
        entry.event_type || 'agent_event',
        entry.message || '',
        JSON.stringify(entry.details ?? {}),
        entry.created_at || nowIso()
      )
      .run()
  }

  return c.json({ ok: true, ingested: logs.length })
})

// ---------------------------------------------------------------------------
// 3b. Mes PC : liste, enregistrement, nouvelles clés, retrait
// ---------------------------------------------------------------------------
app.get('/api/agents', async (c) => {
  const ttl = Number(c.env.AGENT_ONLINE_TTL_SECONDS || 90)
  const { results } = await c.env.DB.prepare(
    `SELECT a.agent_id, a.name, a.last_seen_at, a.version, a.watched_folders, a.revoked_at,
            a.key_nonce IS NOT NULL AS own_keys,
            (SELECT COUNT(*) FROM tasks t
              WHERE t.agent_id = a.agent_id AND t.owner_id = a.owner_id AND t.status = 'pending_agent') AS pending_tasks
     FROM agents a WHERE a.owner_id = ? ORDER BY a.revoked_at IS NOT NULL, a.name`
  )
    .bind(c.get('user').sub)
    .all<{ last_seen_at: string | null; revoked_at: string | null; own_keys: number }>()

  return c.json({
    agents: results.map((a) => ({
      ...a,
      own_keys: Boolean(a.own_keys),
      online: !a.revoked_at && isOnline(a.last_seen_at, ttl),
    })),
  })
})

app.post('/api/agents', async (c) => {
  const body = await c.req.json<{ name?: string }>().catch(() => null)
  const name = String(body?.name ?? '').trim()
  if (!name || name.length > 60) return c.json({ error: 'Donne un nom à ce PC (60 caractères au plus).' }, 400)

  const agentId = `pc-${randomHex(6)}`
  const nonce = randomHex(16)
  await c.env.DB.prepare(
    `INSERT INTO agents (agent_id, name, owner_id, key_nonce, created_at) VALUES (?, ?, ?, ?, ?)`
  )
    .bind(agentId, name, c.get('user').sub, nonce, nowIso())
    .run()

  // Seule fois où les clés sont affichées.
  return c.json({ ok: true, agent_id: agentId, name, ...(await agentKeys(c.env, agentId, nonce)) }, 201)
})

/** Donne ses propres clés à un PC (ancien PC au jeton commun, ou clés perdues). Les anciennes cessent de marcher. */
app.post('/api/agents/:id/keys', async (c) => {
  const id = c.req.param('id')
  const nonce = randomHex(16)
  const res = await c.env.DB.prepare(
    `UPDATE agents SET key_nonce = ?, revoked_at = NULL WHERE agent_id = ? AND owner_id = ?`
  )
    .bind(nonce, id, c.get('user').sub)
    .run()
  if (!res.meta.changes) return c.json({ error: 'PC introuvable.' }, 404)
  return c.json({ ok: true, agent_id: id, ...(await agentKeys(c.env, id, nonce)) })
})

app.post('/api/agents/:id/revoke', async (c) => {
  const id = c.req.param('id')
  const owner = c.get('user').sub
  const res = await c.env.DB.prepare(
    `UPDATE agents SET revoked_at = ?, status = 'offline' WHERE agent_id = ? AND owner_id = ? AND revoked_at IS NULL`
  )
    .bind(nowIso(), id, owner)
    .run()
  if (!res.meta.changes) return c.json({ error: 'PC introuvable.' }, 404)
  await c.env.DB.prepare(
    `UPDATE tasks SET status = 'rejected', result_json = ?, completed_at = ?
     WHERE agent_id = ? AND owner_id = ? AND status IN ('pending_agent', 'pending_confirmation')`
  )
    .bind(JSON.stringify({ error: 'PC retiré du hub.' }), nowIso(), id, owner)
    .run()
  return c.json({ ok: true })
})

// ---------------------------------------------------------------------------
// 4. Endpoints Tableau de bord, Activités & Dispatch de tâches
// ---------------------------------------------------------------------------
app.get('/api/dashboard/summary', async (c) => {
  const ttl = Number(c.env.AGENT_ONLINE_TTL_SECONDS || 90)
  const owner = c.get('user').sub
  const agent = await isAgentCurrentlyOnline(c.env.DB, ttl, owner)

  const autoStats = await c.env.DB.prepare(
    `SELECT
       COUNT(*) AS total,
       SUM(CASE WHEN enabled = 1 THEN 1 ELSE 0 END) AS active,
       SUM(CASE WHEN enabled = 0 THEN 1 ELSE 0 END) AS paused
     FROM automations WHERE owner_id = ?`
  ).bind(owner).first<{ total: number; active: number | null; paused: number | null }>()

  const taskStats = await c.env.DB.prepare(
    `SELECT
       COUNT(*) AS total_tasks,
       SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed_tasks,
       SUM(CASE WHEN status = 'pending_agent' THEN 1 ELSE 0 END) AS pending_tasks
     FROM tasks WHERE owner_id = ?`
  ).bind(owner).first<{ total_tasks: number; completed_tasks: number | null; pending_tasks: number | null }>()

  const totalTasks = taskStats?.total_tasks || 0
  const completedTasks = taskStats?.completed_tasks || 0
  const successRate = totalTasks > 0 ? Math.round((completedTasks / totalTasks) * 100) : 100

  const { results: recentLogs } = await c.env.DB.prepare(
    `SELECT id, source, agent_id, level, event_type, message, created_at
     FROM activity_logs
     WHERE owner_id = ?
     ORDER BY id DESC
     LIMIT 8`
  ).bind(owner).all()

  const { results: chartRows } = await c.env.DB.prepare(
    `SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS count
     FROM activity_logs
     WHERE owner_id = ?
     GROUP BY day
     ORDER BY day DESC
     LIMIT 7`
  ).bind(owner).all<{ day: string; count: number }>()

  return c.json({
    automations: {
      total: autoStats?.total || 0,
      active: autoStats?.active || 0,
      paused: autoStats?.paused || 0,
    },
    tasks: {
      executed: totalTasks,
      completed: completedTasks,
      pendingAgent: taskStats?.pending_tasks || 0,
      successRate,
    },
    connections: {
      cloudOnline: true,
      agentOnline: agent.online,
      lastAgentSeen: agent.lastSeen,
    },
    recentActivity: recentLogs,
    activitySeries: [...chartRows].reverse(),
  })
})

app.get('/api/activity', async (c) => {
  const statusFilter = c.req.query('status')

  let tasksQuery = `SELECT task_id, idempotency_key, agent_id, action, payload_json, status, result_json, created_at, completed_at
                    FROM tasks WHERE owner_id = ?`
  const owner = c.get('user').sub
  const bindings: string[] = [owner]
  if (statusFilter && statusFilter !== 'all') {
    tasksQuery += ` AND status = ?`
    bindings.push(statusFilter)
  }
  tasksQuery += ` ORDER BY created_at DESC LIMIT 50`

  const { results: tasks } = await c.env.DB.prepare(tasksQuery).bind(...bindings).all()

  const { results: logs } = await c.env.DB.prepare(
    `SELECT id, source, agent_id, level, event_type, message, details_json, created_at
     FROM activity_logs
     WHERE owner_id = ?
     ORDER BY id DESC
     LIMIT 50`
  ).bind(owner).all()

  return c.json({ tasks, logs })
})

app.post('/api/tasks/dispatch', async (c) => {
  const body = await c.req
    .json<{ agent_id?: string; action?: string; payload?: Record<string, unknown> }>()
    .catch(() => null)

  if (!body?.action || !ALLOWED_AGENT_ACTIONS.has(body.action)) {
    return c.json({ error: 'Action invalide ou non autorisée.' }, 400)
  }

  const owner = c.get('user').sub
  const target = await resolveTarget(c.env.DB, owner, body.agent_id)
  if (!target.ok) return c.json({ error: target.error }, target.status)
  const agentId = target.agentId
  const taskId = await queueTask(c.env.DB, {
    prefix: 'task',
    ownerId: owner,
    agentId,
    action: body.action,
    payloadJson: JSON.stringify(body.payload || {}),
  })

  await c.env.DB.prepare(
    `INSERT INTO activity_logs (source, owner_id, agent_id, level, event_type, message, details_json, created_at)
     VALUES ('cloud', ?, ?, 'INFO', 'task_queued', ?, ?, ?)`
  )
    .bind(
      owner,
      agentId,
      `Tâche '${body.action}' mise en file d'attente pour ${agentId}`,
      JSON.stringify({ task_id: taskId }),
      nowIso()
    )
    .run()

  return c.json({ ok: true, task_id: taskId, agent_id: agentId, status: 'pending_agent' }, 201)
})

// ---------------------------------------------------------------------------
// 5. Mes Automatisations (CRUD + Exécution) & Webhook Activepieces
// ---------------------------------------------------------------------------
app.get('/api/automations', async (c) => {
  const { results } = await c.env.DB.prepare(
    `SELECT id, name, description, target, action, payload_json, cron_expr, enabled, last_run_at, created_at, agent_id
     FROM automations
     WHERE owner_id = ?
     ORDER BY created_at DESC`
  ).bind(c.get('user').sub).all()
  return c.json({ automations: results })
})

app.post('/api/automations', async (c) => {
  const body = await c.req
    .json<{
      name?: string
      description?: string
      target?: 'agent' | 'cloud'
      action?: string
      payload?: Record<string, unknown>
      cron_expr?: string | null
      agent_id?: string | null
    }>()
    .catch(() => null)

  if (!body?.name?.trim() || !body?.action) {
    return c.json({ error: 'Nom et action requis.' }, 400)
  }

  const target = body.target === 'cloud' ? 'cloud' : 'agent'
  if (target === 'agent' && !ALLOWED_AGENT_ACTIONS.has(body.action)) {
    return c.json({ error: `Action agent non autorisée : ${body.action}` }, 400)
  }

  const owner = c.get('user').sub
  if (body.agent_id) {
    const chosen = await resolveTarget(c.env.DB, owner, body.agent_id)
    if (!chosen.ok) return c.json({ error: chosen.error }, chosen.status)
  }

  const id = `auto-${crypto.randomUUID().slice(0, 10)}`
  const created = nowIso()

  await c.env.DB.prepare(
    `INSERT INTO automations (id, name, description, target, action, payload_json, cron_expr, enabled, created_at, owner_id, agent_id)
     VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)`
  )
    .bind(
      id,
      body.name.trim(),
      (body.description || '').trim(),
      target,
      body.action,
      JSON.stringify(body.payload || {}),
      body.cron_expr || null,
      created,
      owner,
      body.agent_id || null
    )
    .run()

  await c.env.DB.prepare(
    `INSERT INTO activity_logs (source, owner_id, level, event_type, message, details_json, created_at)
     VALUES ('cloud', ?, 'INFO', 'automation_created', ?, ?, ?)`
  )
    .bind(owner, `Automatisation créée : ${body.name.trim()}`, JSON.stringify({ automation_id: id }), created)
    .run()

  return c.json({ ok: true, id }, 201)
})

app.patch('/api/automations/:id', async (c) => {
  const id = c.req.param('id')
  const owner = c.get('user').sub
  const body = await c.req.json<{ enabled?: boolean; agent_id?: string | null }>().catch(() => null)
  const hasEnabled = typeof body?.enabled === 'boolean'
  const hasAgent = body?.agent_id === null || typeof body?.agent_id === 'string'
  if (!body || (!hasEnabled && !hasAgent)) {
    return c.json({ error: 'Champ enabled ou agent_id requis.' }, 400)
  }
  if (body.agent_id) {
    const chosen = await resolveTarget(c.env.DB, owner, body.agent_id)
    if (!chosen.ok) return c.json({ error: chosen.error }, chosen.status)
  }

  const res = await c.env.DB.prepare(
    `UPDATE automations SET
       enabled = CASE WHEN ? THEN ? ELSE enabled END,
       agent_id = CASE WHEN ? THEN ? ELSE agent_id END
     WHERE id = ? AND owner_id = ?`
  )
    .bind(hasEnabled ? 1 : 0, body.enabled ? 1 : 0, hasAgent ? 1 : 0, body.agent_id || null, id, owner)
    .run()
  if (!res.meta.changes) return c.json({ error: 'Automatisation introuvable.' }, 404)

  return c.json({ ok: true, id, enabled: body.enabled, agent_id: body.agent_id })
})

app.post('/api/automations/:id/run', async (c) => {
  const owner = c.get('user').sub
  const id = c.req.param('id')
  const auto = await c.env.DB.prepare(
    `SELECT id, name, target, action, payload_json, agent_id FROM automations WHERE id = ? AND owner_id = ?`
  )
    .bind(id, owner)
    .first<{
      id: string
      name: string
      target: string
      action: string
      payload_json: string
      agent_id: string | null
    }>()

  if (!auto) {
    return c.json({ error: 'Automatisation introuvable.' }, 404)
  }

  const ts = nowIso()
  const markRun = () =>
    c.env.DB.prepare(`UPDATE automations SET last_run_at = ? WHERE id = ?`).bind(ts, id).run()

  if (auto.target === 'agent') {
    const target = await resolveTarget(c.env.DB, owner, auto.agent_id)
    if (!target.ok) return c.json({ error: target.error }, target.status)
    await markRun()
    const taskId = await queueTask(c.env.DB, {
      prefix: 'task',
      ownerId: owner,
      agentId: target.agentId,
      action: auto.action,
      payloadJson: auto.payload_json,
      automationId: id,
    })
    return c.json({ ok: true, task_id: taskId, agent_id: target.agentId, status: 'pending_agent' })
  }
  await markRun()

  await c.env.DB.prepare(
    `INSERT INTO activity_logs (source, owner_id, level, event_type, message, details_json, created_at)
     VALUES ('cloud', ?, 'INFO', 'cloud_automation_run', ?, ?, ?)`
  )
    .bind(owner, `Automatisation cloud exécutée : ${auto.name}`, auto.payload_json, ts)
    .run()

  return c.json({ ok: true, status: 'completed' })
})

app.delete('/api/automations/:id', async (c) => {
  const id = c.req.param('id')
  await c.env.DB.prepare(`DELETE FROM automations WHERE id = ? AND owner_id = ?`)
    .bind(id, c.get('user').sub)
   .run()
  return c.json({ ok: true })
})

app.post('/api/webhooks/activepieces/:automationId', async (c) => {
  const expectedSecret = c.env.WEBHOOK_SECRET || ''
  const providedSecret = c.req.header('X-Webhook-Secret') || c.req.query('secret') || ''
  if (expectedSecret && providedSecret !== expectedSecret) {
    return c.json({ error: 'Secret webhook invalide.' }, 401)
  }

  const automationId = c.req.param('automationId')
  const auto = await c.env.DB.prepare(
    `SELECT id, name, target, action, payload_json, enabled, owner_id, agent_id FROM automations WHERE id = ?`
  )
    .bind(automationId)
    .first<{
      id: string
      name: string
      target: string
      action: string
      payload_json: string
      enabled: number
      owner_id: string
      agent_id: string | null
    }>()

  if (!auto) return c.json({ error: 'Automatisation introuvable.' }, 404)
  if (!auto.enabled) return c.json({ error: 'Automatisation en pause.' }, 409)

  const target = await resolveTarget(c.env.DB, auto.owner_id, auto.agent_id)
  if (!target.ok) return c.json({ error: target.error }, target.status)

  await c.env.DB.prepare(`UPDATE automations SET last_run_at = ? WHERE id = ?`)
    .bind(nowIso(), automationId)
    .run()
  const taskId = await queueTask(c.env.DB, {
    prefix: 'wh',
    ownerId: auto.owner_id,
    agentId: target.agentId,
    action: auto.action,
    payloadJson: auto.payload_json,
    automationId,
  })

  return c.json({ ok: true, task_id: taskId, queued_for_agent: true })
})

// ---------------------------------------------------------------------------
// 5b. Export de sauvegarde D1 (JSON)
// ---------------------------------------------------------------------------
app.get('/api/backup/export', async (c) => {
  const owner = c.get('user').sub
  const { results: automations } = await c.env.DB.prepare('SELECT * FROM automations WHERE owner_id = ?')
    .bind(owner)
    .all()
  const { results: tasks } = await c.env.DB.prepare(
    'SELECT * FROM tasks WHERE owner_id = ? ORDER BY created_at DESC LIMIT 500'
  )
    .bind(owner)
    .all()
  const { results: logs } = await c.env.DB.prepare(
    'SELECT * FROM activity_logs WHERE owner_id = ? ORDER BY id DESC LIMIT 500'
  )
    .bind(owner)
    .all()

  return c.json({
    exported_at: nowIso(),
    version: '1.0',
    automations,
    tasks,
    activity_logs: logs,
  })
})

// ---------------------------------------------------------------------------
// 6. Proxy IA sécurisé (Gemini Flash / Groq — clés jamais exposées)
// ---------------------------------------------------------------------------
app.get('/api/ai/status', (c) => {
  return c.json({
    geminiConfigured: Boolean(c.env.GEMINI_API_KEY && c.env.GEMINI_API_KEY.trim()),
    groqConfigured: Boolean(c.env.GROQ_API_KEY && c.env.GROQ_API_KEY.trim()),
  })
})

app.post('/api/ai/generate-workflow', async (c) => {
  const body = await c.req
    .json<{
      provider?: 'gemini' | 'groq'
      model?: string
      systemPrompt?: string
      userPrompt?: string
    }>()
    .catch(() => null)

  if (!body?.userPrompt?.trim()) {
    return c.json({ error: 'Décris le workflow souhaité.' }, 400)
  }

  const provider = body.provider === 'groq' ? 'groq' : 'gemini'
  const systemInstruction = [
    'Tu es l’architecte d’automatisation de NEMESIS.',
    'Réponds UNIQUEMENT en JSON valide sans markdown autour, avec cette structure exacte :',
    '{"name": "...", "description": "...", "target": "agent", "action": "sort_downloads|scan_folder|undo_batch|ping", "payload": {"dry_run": true}, "cron_expr": null, "steps": [{"type": "trigger|condition|action|result", "label": "...", "detail": "..."}]}',
    'Ne propose jamais de commande shell arbitraire. Utilise uniquement les actions autorisées : sort_downloads, scan_folder, undo_batch, ping.',
    body.systemPrompt ? `Instructions utilisateur : ${body.systemPrompt}` : '',
  ]
    .filter(Boolean)
    .join('\n')

  let rawText = ''

  if (provider === 'gemini') {
    const apiKey = c.env.GEMINI_API_KEY?.trim()
    if (!apiKey) {
      return c.json(
        {
          error:
            'Clé GEMINI_API_KEY absente côté serveur. Ajoute-la dans cloud-hub/.dev.vars (en local) ou via wrangler secret put GEMINI_API_KEY.',
        },
        400
      )
    }
    const model = body.model || 'gemini-3.5-flash-lite'
    const resp = await fetch(
      `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-goog-api-key': apiKey },
        body: JSON.stringify({
          systemInstruction: { parts: [{ text: systemInstruction }] },
          contents: [{ role: 'user', parts: [{ text: body.userPrompt }] }],
          generationConfig: { responseMimeType: 'application/json' },
        }),
      }
    )
    if (!resp.ok) {
      return c.json({ error: `Erreur API Gemini (HTTP ${resp.status}).` }, 502)
    }
    const data = (await resp.json()) as {
      candidates?: Array<{ content?: { parts?: Array<{ text?: string }> } }>
    }
    rawText = data.candidates?.[0]?.content?.parts?.[0]?.text || ''
  } else {
    const apiKey = c.env.GROQ_API_KEY?.trim()
    if (!apiKey) {
      return c.json(
        {
          error:
            'Clé GROQ_API_KEY absente côté serveur. Ajoute-la dans cloud-hub/.dev.vars (en local) ou via wrangler secret put GROQ_API_KEY.',
        },
        400
      )
    }
    const model = body.model || 'openai/gpt-oss-120b'
    const resp = await fetch('https://api.groq.com/openai/v1/chat/completions', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${apiKey}`,
      },
      body: JSON.stringify({
        model,
        response_format: { type: 'json_object' },
        messages: [
          { role: 'system', content: systemInstruction },
          { role: 'user', content: body.userPrompt },
        ],
      }),
    })
    if (!resp.ok) {
      return c.json({ error: `Erreur API Groq (HTTP ${resp.status}).` }, 502)
    }
    const data = (await resp.json()) as {
      choices?: Array<{ message?: { content?: string } }>
    }
    rawText = data.choices?.[0]?.message?.content || ''
  }

  try {
    const proposal = JSON.parse(rawText) as {
      name: string
      description: string
      target: 'agent' | 'cloud'
      action: string
      payload?: Record<string, unknown>
      cron_expr?: string | null
      steps?: Array<{ type: string; label: string; detail: string }>
    }
    if (!ALLOWED_AGENT_ACTIONS.has(proposal.action)) {
      proposal.action = 'scan_folder'
    }
    return c.json({ proposal })
  } catch {
    return c.json({ error: 'Réponse IA invalide (JSON non conforme).', raw: rawText }, 502)
  }
})

// ---------------------------------------------------------------------------
// 7. Cron Trigger Cloudflare (Exécuté toutes les 5 min même PC éteint)
// ---------------------------------------------------------------------------
export default {
  fetch: app.fetch,
  async scheduled(_controller: ScheduledController, env: Env): Promise<void> {
    const ts = nowIso()

    // Récupère les automatisations actives avec une planification Cron
    const { results: scheduledAutos } = await env.DB.prepare(
      `SELECT id, name, target, action, payload_json, last_run_at, owner_id, agent_id
       FROM automations
       WHERE enabled = 1 AND cron_expr IS NOT NULL AND cron_expr != ''`
    ).all<{
      id: string
      name: string
      target: string
      action: string
      payload_json: string
      last_run_at: string | null
      owner_id: string
      agent_id: string | null
    }>()

    let queuedCount = 0
    for (const auto of scheduledAutos) {
      // Évite de relancer plus d'une fois par heure par défaut si déjà exécutée récemment
      if (auto.last_run_at) {
        const elapsedMs = Date.now() - Date.parse(auto.last_run_at)
        if (elapsedMs >= 0 && elapsedMs < 55 * 60 * 1000) {
          continue
        }
      }

      try {
        if (auto.target === 'agent') {
          // PC éteint : une seule tâche attend son retour, pas une par heure.
          const waiting = await env.DB.prepare(
            `SELECT 1 FROM tasks WHERE automation_id = ? AND status = 'pending_agent' LIMIT 1`
          )
            .bind(auto.id)
            .first()
          if (waiting) continue
          const target = await resolveTarget(env.DB, auto.owner_id, auto.agent_id)
          if (!target.ok) {
            console.warn(`Automatisation ${auto.id} ignorée : ${target.error}`)
            continue
          }
          await queueTask(env.DB, {
            prefix: 'cron',
            ownerId: auto.owner_id,
            agentId: target.agentId,
            action: auto.action,
            payloadJson: auto.payload_json,
            automationId: auto.id,
          })
          queuedCount++
        }
        await env.DB.prepare(`UPDATE automations SET last_run_at = ? WHERE id = ?`).bind(ts, auto.id).run()
      } catch (error) {
        // Une automatisation en panne ne doit pas arrêter celles des autres PC.
        console.error(`Automatisation ${auto.id} en échec`, error)
      }
    }

    await env.DB.prepare(
      `INSERT INTO activity_logs (source, level, event_type, message, details_json, created_at)
       VALUES ('cloud', 'INFO', 'cron_tick', ?, ?, ?)`
    )
      .bind(
        `Cron Hub exécuté (${queuedCount} tâche(s) planifiée(s) mise(s) en file)`,
        JSON.stringify({ queued: queuedCount }),
        ts
      )
      .run()
  },
}
