import { Hono } from 'hono'
import { cors } from 'hono/cors'
import type { Env, JwtPayload } from './types'
import { signJwt, timingSafeEqual, verifyHmacHex, verifyJwt } from './crypto'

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

async function isAgentCurrentlyOnline(db: D1Database, ttlSeconds: number): Promise<{ online: boolean; lastSeen: string | null }> {
  const row = await db
    .prepare('SELECT last_seen_at FROM agents ORDER BY last_seen_at DESC LIMIT 1')
    .first<{ last_seen_at: string | null }>()

  if (!row || !row.last_seen_at) {
    return { online: false, lastSeen: null }
  }

  const diffMs = Date.now() - Date.parse(row.last_seen_at)
  return {
    online: diffMs >= 0 && diffMs <= ttlSeconds * 1000,
    lastSeen: row.last_seen_at,
  }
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
    { sub: 'owner-1', email: adminEmail, role: 'owner' },
    c.env.JWT_SECRET
  )

  return c.json({
    token,
    user: { email: adminEmail, role: 'owner' },
  })
})

// Middleware JWT pour les routes utilisateur protégées
app.use('/api/dashboard/*', async (c, next) => {
  const auth = c.req.header('Authorization') || ''
  const token = auth.startsWith('Bearer ') ? auth.slice(7) : ''
  const payload = await verifyJwt(token, c.env.JWT_SECRET)
  if (!payload) return c.json({ error: 'Non autorisé.' }, 401)
  c.set('user', payload)
  await next()
})

app.use('/api/activity*', async (c, next) => {
  const auth = c.req.header('Authorization') || ''
  const token = auth.startsWith('Bearer ') ? auth.slice(7) : ''
  const payload = await verifyJwt(token, c.env.JWT_SECRET)
  if (!payload) return c.json({ error: 'Non autorisé.' }, 401)
  c.set('user', payload)
  await next()
})

app.use('/api/tasks/*', async (c, next) => {
  const auth = c.req.header('Authorization') || ''
  const token = auth.startsWith('Bearer ') ? auth.slice(7) : ''
  const payload = await verifyJwt(token, c.env.JWT_SECRET)
  if (!payload) return c.json({ error: 'Non autorisé.' }, 401)
  c.set('user', payload)
  await next()
})

app.use('/api/automations*', async (c, next) => {
  const auth = c.req.header('Authorization') || ''
  const token = auth.startsWith('Bearer ') ? auth.slice(7) : ''
  const payload = await verifyJwt(token, c.env.JWT_SECRET)
  if (!payload) return c.json({ error: 'Non autorisé.' }, 401)
  c.set('user', payload)
  await next()
})

app.use('/api/ai/*', async (c, next) => {
  const auth = c.req.header('Authorization') || ''
  const token = auth.startsWith('Bearer ') ? auth.slice(7) : ''
  const payload = await verifyJwt(token, c.env.JWT_SECRET)
  if (!payload) return c.json({ error: 'Non autorisé.' }, 401)
  c.set('user', payload)
  await next()
})

app.use('/api/backup/*', async (c, next) => {
  const auth = c.req.header('Authorization') || ''
  const token = auth.startsWith('Bearer ') ? auth.slice(7) : ''
  const payload = await verifyJwt(token, c.env.JWT_SECRET)
  if (!payload) return c.json({ error: 'Non autorisé.' }, 401)
  c.set('user', payload)
  await next()
})

// ---------------------------------------------------------------------------
// 3. Endpoints Agent Windows (Authentification Token + Signature HMAC-SHA256)
// ---------------------------------------------------------------------------
function checkAgentBearer(authHeader: string | undefined, expectedToken: string): boolean {
  if (!authHeader || !expectedToken) return false
  const token = authHeader.startsWith('Bearer ') ? authHeader.slice(7) : ''
  return timingSafeEqual(token, expectedToken)
}

app.post('/api/agent/heartbeat', async (c) => {
  if (!checkAgentBearer(c.req.header('Authorization'), c.env.AGENT_TOKEN)) {
    return c.json({ error: 'Token agent invalide.' }, 401)
  }

  const rawBody = await c.req.text()
  const sig = c.req.header('X-Nemesis-Signature') || ''
  const validSig = await verifyHmacHex(rawBody, sig, c.env.HMAC_SECRET)
  if (!validSig) {
    return c.json({ error: 'Signature HMAC invalide.' }, 401)
  }

  const data = JSON.parse(rawBody) as {
    agent_id?: string
    version?: string
    watched_folders?: number
  }
  const agentId = data.agent_id || 'win-pc-01'

  await c.env.DB.prepare(
    `INSERT INTO agents (agent_id, name, last_seen_at, status, version, watched_folders)
     VALUES (?, ?, ?, 'online', ?, ?)
     ON CONFLICT(agent_id) DO UPDATE SET
       last_seen_at = excluded.last_seen_at,
       status = 'online',
       version = excluded.version,
       watched_folders = excluded.watched_folders`
  )
    .bind(agentId, agentId, nowIso(), data.version || '0.5.0', data.watched_folders ?? 0)
    .run()

  return c.json({ ok: true, received_at: nowIso() })
})

app.get('/api/agent/tasks/pending', async (c) => {
  if (!checkAgentBearer(c.req.header('Authorization'), c.env.AGENT_TOKEN)) {
    return c.json({ error: 'Token agent invalide.' }, 401)
  }

  const agentId = c.req.query('agent_id') || 'win-pc-01'
  const { results } = await c.env.DB.prepare(
    `SELECT task_id, idempotency_key, action, payload_json
     FROM tasks
     WHERE agent_id = ? AND status = 'pending_agent'
     ORDER BY created_at ASC
     LIMIT 20`
  )
    .bind(agentId)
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
  if (!checkAgentBearer(c.req.header('Authorization'), c.env.AGENT_TOKEN)) {
    return c.json({ error: 'Token agent invalide.' }, 401)
  }

  const rawBody = await c.req.text()
  const sig = c.req.header('X-Nemesis-Signature') || ''
  if (!(await verifyHmacHex(rawBody, sig, c.env.HMAC_SECRET))) {
    return c.json({ error: 'Signature HMAC invalide.' }, 401)
  }

  const taskId = c.req.param('taskId')
  const data = JSON.parse(rawBody) as { status?: string; result?: unknown }
  const status = data.status || 'completed'

  await c.env.DB.prepare(
    `UPDATE tasks SET status = ?, result_json = ?, completed_at = ? WHERE task_id = ?`
  )
    .bind(status, JSON.stringify(data.result ?? {}), nowIso(), taskId)
    .run()

  return c.json({ ok: true })
})

app.post('/api/agent/logs/batch', async (c) => {
  if (!checkAgentBearer(c.req.header('Authorization'), c.env.AGENT_TOKEN)) {
    return c.json({ error: 'Token agent invalide.' }, 401)
  }

  const rawBody = await c.req.text()
  const sig = c.req.header('X-Nemesis-Signature') || ''
  if (!(await verifyHmacHex(rawBody, sig, c.env.HMAC_SECRET))) {
    return c.json({ error: 'Signature HMAC invalide.' }, 401)
  }

  const data = JSON.parse(rawBody) as {
    agent_id?: string
    logs?: Array<{
      level: string
      event_type: string
      message: string
      details?: unknown
      created_at?: string
    }>
  }

  const agentId = data.agent_id || 'win-pc-01'
  const logs = Array.isArray(data.logs) ? data.logs : []

  for (const entry of logs) {
    await c.env.DB.prepare(
      `INSERT INTO activity_logs (source, agent_id, level, event_type, message, details_json, created_at)
       VALUES ('agent', ?, ?, ?, ?, ?, ?)`
    )
      .bind(
        agentId,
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
// 4. Endpoints Tableau de bord, Activités & Dispatch de tâches
// ---------------------------------------------------------------------------
app.get('/api/dashboard/summary', async (c) => {
  const ttl = Number(c.env.AGENT_ONLINE_TTL_SECONDS || 90)
  const agent = await isAgentCurrentlyOnline(c.env.DB, ttl)

  const autoStats = await c.env.DB.prepare(
    `SELECT
       COUNT(*) AS total,
       SUM(CASE WHEN enabled = 1 THEN 1 ELSE 0 END) AS active,
       SUM(CASE WHEN enabled = 0 THEN 1 ELSE 0 END) AS paused
     FROM automations`
  ).first<{ total: number; active: number | null; paused: number | null }>()

  const taskStats = await c.env.DB.prepare(
    `SELECT
       COUNT(*) AS total_tasks,
       SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed_tasks,
       SUM(CASE WHEN status = 'pending_agent' THEN 1 ELSE 0 END) AS pending_tasks
     FROM tasks`
  ).first<{ total_tasks: number; completed_tasks: number | null; pending_tasks: number | null }>()

  const totalTasks = taskStats?.total_tasks || 0
  const completedTasks = taskStats?.completed_tasks || 0
  const successRate = totalTasks > 0 ? Math.round((completedTasks / totalTasks) * 100) : 100

  const { results: recentLogs } = await c.env.DB.prepare(
    `SELECT id, source, agent_id, level, event_type, message, created_at
     FROM activity_logs
     ORDER BY id DESC
     LIMIT 8`
  ).all()

  const { results: chartRows } = await c.env.DB.prepare(
    `SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS count
     FROM activity_logs
     GROUP BY day
     ORDER BY day DESC
     LIMIT 7`
  ).all<{ day: string; count: number }>()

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
                    FROM tasks`
  const bindings: string[] = []
  if (statusFilter && statusFilter !== 'all') {
    tasksQuery += ` WHERE status = ?`
    bindings.push(statusFilter)
  }
  tasksQuery += ` ORDER BY created_at DESC LIMIT 50`

  const stmt = c.env.DB.prepare(tasksQuery)
  const { results: tasks } = bindings.length ? await stmt.bind(...bindings).all() : await stmt.all()

  const { results: logs } = await c.env.DB.prepare(
    `SELECT id, source, agent_id, level, event_type, message, details_json, created_at
     FROM activity_logs
     ORDER BY id DESC
     LIMIT 50`
  ).all()

  return c.json({ tasks, logs })
})

app.post('/api/tasks/dispatch', async (c) => {
  const body = await c.req
    .json<{ agent_id?: string; action?: string; payload?: Record<string, unknown> }>()
    .catch(() => null)

  if (!body?.action || !ALLOWED_AGENT_ACTIONS.has(body.action)) {
    return c.json({ error: 'Action invalide ou non autorisée.' }, 400)
  }

  const taskId = `task-${crypto.randomUUID().slice(0, 12)}`
  const agentId = body.agent_id || 'win-pc-01'

  await c.env.DB.prepare(
    `INSERT INTO tasks (task_id, idempotency_key, agent_id, action, payload_json, status, created_at)
     VALUES (?, ?, ?, ?, ?, 'pending_agent', ?)`
  )
    .bind(taskId, taskId, agentId, body.action, JSON.stringify(body.payload || {}), nowIso())
    .run()

  await c.env.DB.prepare(
    `INSERT INTO activity_logs (source, agent_id, level, event_type, message, details_json, created_at)
     VALUES ('cloud', ?, 'INFO', 'task_queued', ?, ?, ?)`
  )
    .bind(
      agentId,
      `Tâche '${body.action}' mise en file d'attente pour ${agentId}`,
      JSON.stringify({ task_id: taskId }),
      nowIso()
    )
    .run()

  return c.json({ ok: true, task_id: taskId, status: 'pending_agent' }, 201)
})

// ---------------------------------------------------------------------------
// 5. Mes Automatisations (CRUD + Exécution) & Webhook Activepieces
// ---------------------------------------------------------------------------
app.get('/api/automations', async (c) => {
  const { results } = await c.env.DB.prepare(
    `SELECT id, name, description, target, action, payload_json, cron_expr, enabled, last_run_at, created_at
     FROM automations
     ORDER BY created_at DESC`
  ).all()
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
    }>()
    .catch(() => null)

  if (!body?.name?.trim() || !body?.action) {
    return c.json({ error: 'Nom et action requis.' }, 400)
  }

  const target = body.target === 'cloud' ? 'cloud' : 'agent'
  if (target === 'agent' && !ALLOWED_AGENT_ACTIONS.has(body.action)) {
    return c.json({ error: `Action agent non autorisée : ${body.action}` }, 400)
  }

  const id = `auto-${crypto.randomUUID().slice(0, 10)}`
  const created = nowIso()

  await c.env.DB.prepare(
    `INSERT INTO automations (id, name, description, target, action, payload_json, cron_expr, enabled, created_at)
     VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)`
  )
    .bind(
      id,
      body.name.trim(),
      (body.description || '').trim(),
      target,
      body.action,
      JSON.stringify(body.payload || {}),
      body.cron_expr || null,
      created
    )
    .run()

  await c.env.DB.prepare(
    `INSERT INTO activity_logs (source, level, event_type, message, details_json, created_at)
     VALUES ('cloud', 'INFO', 'automation_created', ?, ?, ?)`
  )
    .bind(`Automatisation créée : ${body.name.trim()}`, JSON.stringify({ automation_id: id }), created)
    .run()

  return c.json({ ok: true, id }, 201)
})

app.patch('/api/automations/:id', async (c) => {
  const id = c.req.param('id')
  const body = await c.req.json<{ enabled?: boolean }>().catch(() => null)
  if (typeof body?.enabled !== 'boolean') {
    return c.json({ error: 'Champ enabled (boolean) requis.' }, 400)
  }

  await c.env.DB.prepare(`UPDATE automations SET enabled = ? WHERE id = ?`)
    .bind(body.enabled ? 1 : 0, id)
    .run()

  return c.json({ ok: true, id, enabled: body.enabled })
})

app.post('/api/automations/:id/run', async (c) => {
  const id = c.req.param('id')
  const auto = await c.env.DB.prepare(
    `SELECT id, name, target, action, payload_json FROM automations WHERE id = ?`
  )
    .bind(id)
    .first<{ id: string; name: string; target: string; action: string; payload_json: string }>()

  if (!auto) {
    return c.json({ error: 'Automatisation introuvable.' }, 404)
  }

  const ts = nowIso()
  await c.env.DB.prepare(`UPDATE automations SET last_run_at = ? WHERE id = ?`).bind(ts, id).run()

  if (auto.target === 'agent') {
    const taskId = `task-${crypto.randomUUID().slice(0, 12)}`
    await c.env.DB.prepare(
      `INSERT INTO tasks (task_id, idempotency_key, automation_id, agent_id, action, payload_json, status, created_at)
       VALUES (?, ?, ?, 'win-pc-01', ?, ?, 'pending_agent', ?)`
    )
      .bind(taskId, taskId, id, auto.action, auto.payload_json, ts)
      .run()

    return c.json({ ok: true, task_id: taskId, status: 'pending_agent' })
  }

  await c.env.DB.prepare(
    `INSERT INTO activity_logs (source, level, event_type, message, details_json, created_at)
     VALUES ('cloud', 'INFO', 'cloud_automation_run', ?, ?, ?)`
  )
    .bind(`Automatisation cloud exécutée : ${auto.name}`, auto.payload_json, ts)
    .run()

  return c.json({ ok: true, status: 'completed' })
})

app.delete('/api/automations/:id', async (c) => {
  const id = c.req.param('id')
  await c.env.DB.prepare(`DELETE FROM automations WHERE id = ?`).bind(id).run()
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
    `SELECT id, name, target, action, payload_json, enabled FROM automations WHERE id = ?`
  )
    .bind(automationId)
    .first<{
      id: string
      name: string
      target: string
      action: string
      payload_json: string
      enabled: number
    }>()

  if (!auto) return c.json({ error: 'Automatisation introuvable.' }, 404)
  if (!auto.enabled) return c.json({ error: 'Automatisation en pause.' }, 409)

  const ts = nowIso()
  await c.env.DB.prepare(`UPDATE automations SET last_run_at = ? WHERE id = ?`)
    .bind(ts, automationId)
    .run()

  const taskId = `wh-${crypto.randomUUID().slice(0, 12)}`
  await c.env.DB.prepare(
    `INSERT INTO tasks (task_id, idempotency_key, automation_id, agent_id, action, payload_json, status, created_at)
     VALUES (?, ?, ?, 'win-pc-01', ?, ?, 'pending_agent', ?)`
  )
    .bind(taskId, taskId, automationId, auto.action, auto.payload_json, ts)
    .run()

  return c.json({ ok: true, task_id: taskId, queued_for_agent: true })
})

// ---------------------------------------------------------------------------
// 5b. Export de sauvegarde D1 (JSON)
// ---------------------------------------------------------------------------
app.get('/api/backup/export', async (c) => {
  const { results: automations } = await c.env.DB.prepare('SELECT * FROM automations').all()
  const { results: tasks } = await c.env.DB.prepare(
    'SELECT * FROM tasks ORDER BY created_at DESC LIMIT 500'
  ).all()
  const { results: logs } = await c.env.DB.prepare(
    'SELECT * FROM activity_logs ORDER BY id DESC LIMIT 500'
  ).all()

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
      `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent?key=${encodeURIComponent(apiKey)}`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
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
    const model = body.model || 'llama-3.3-70b-versatile'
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
      `SELECT id, name, target, action, payload_json, last_run_at
       FROM automations
       WHERE enabled = 1 AND cron_expr IS NOT NULL AND cron_expr != ''`
    ).all<{
      id: string
      name: string
      target: string
      action: string
      payload_json: string
      last_run_at: string | null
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

      await env.DB.prepare(`UPDATE automations SET last_run_at = ? WHERE id = ?`)
        .bind(ts, auto.id)
        .run()

      if (auto.target === 'agent') {
        const taskId = `cron-${crypto.randomUUID().slice(0, 12)}`
        await env.DB.prepare(
          `INSERT INTO tasks (task_id, idempotency_key, automation_id, agent_id, action, payload_json, status, created_at)
           VALUES (?, ?, ?, 'win-pc-01', ?, ?, 'pending_agent', ?)`
        )
          .bind(taskId, taskId, auto.id, auto.action, auto.payload_json, ts)
          .run()
        queuedCount++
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
