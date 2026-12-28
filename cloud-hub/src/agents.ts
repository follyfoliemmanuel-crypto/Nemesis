import type { Context } from 'hono'
import { hmacSha256Hex, timingSafeEqual, verifyHmacHex } from './crypto'
import type { Env } from './types'

/** Compte unique du hub. Les PC installés avant la gestion multi-PC lui appartiennent. */
export const OWNER_ID = 'owner-1'
/** Nom fixe des premières versions. */
export const LEGACY_AGENT_ID = 'win-pc-01'

const AGENT_ID_RE = /^[A-Za-z0-9._-]{1,64}$/

interface AgentRow {
  agent_id: string
  owner_id: string
  key_nonce: string | null
  revoked_at: string | null
}

export type AgentAuth =
  | { ok: true; agentId: string; ownerId: string; data: Record<string, unknown> }
  | { ok: false; status: 400 | 401 | 403; error: string }

export function randomHex(bytes: number): string {
  return Array.from(crypto.getRandomValues(new Uint8Array(bytes)))
    .map((b) => b.toString(16).padStart(2, '0'))
    .join('')
}

/**
 * Clés propres à un PC, recalculées à partir de JWT_SECRET (que les PC ne connaissent jamais) et d'un
 * nombre aléatoire. Aucune clé n'est donc enregistrée dans la base ; changer le nombre les annule.
 */
export async function agentKeys(
  env: Env,
  agentId: string,
  nonce: string
): Promise<{ token: string; hmac_secret: string }> {
  return {
    token: await hmacSha256Hex(`agent-token:${agentId}:${nonce}`, env.JWT_SECRET),
    hmac_secret: await hmacSha256Hex(`agent-sign:${agentId}:${nonce}`, env.JWT_SECRET),
  }
}

/** Vérifie qui parle (jeton), que le message est intact (signature) et que le PC ne se fait pas passer pour un autre. */
export async function authenticateAgent(
  c: Context<{ Bindings: Env; Variables: any }>,
  rawBody: string | null
): Promise<AgentAuth> {
  let data: Record<string, unknown> = {}
  if (rawBody !== null) {
    try {
      const parsed: unknown = JSON.parse(rawBody)
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) throw new Error()
      data = parsed as Record<string, unknown>
    } catch {
      return { ok: false, status: 400, error: 'Message illisible.' }
    }
  }

  const claimed = [c.req.header('X-Agent-Id'), c.req.query('agent_id'), data.agent_id]
    .filter((v) => v !== undefined && v !== null && v !== '')
    .map(String)
  const agentId = claimed[0] ?? LEGACY_AGENT_ID
  if (!AGENT_ID_RE.test(agentId)) return { ok: false, status: 400, error: 'Nom de PC invalide.' }

  const row = await c.env.DB.prepare(
    'SELECT agent_id, owner_id, key_nonce, revoked_at FROM agents WHERE agent_id = ?'
  )
    .bind(agentId)
    .first<AgentRow>()

  // Un PC enregistré n'accepte que ses propres clés : le jeton commun ne permet plus de prendre sa place.
  const expected = row?.key_nonce
    ? await agentKeys(c.env, agentId, row.key_nonce)
    : { token: c.env.AGENT_TOKEN, hmac_secret: c.env.HMAC_SECRET }

  const auth = c.req.header('Authorization') || ''
  const token = auth.startsWith('Bearer ') ? auth.slice(7) : ''
  if (!expected.token || !timingSafeEqual(token, expected.token)) {
    return { ok: false, status: 401, error: 'Token agent invalide.' }
  }
  if (rawBody !== null) {
    const signature = c.req.header('X-Nemesis-Signature') || ''
    if (!(await verifyHmacHex(rawBody, signature, expected.hmac_secret))) {
      return { ok: false, status: 401, error: 'Signature HMAC invalide.' }
    }
  }
  if (claimed.some((id) => id !== agentId)) {
    return { ok: false, status: 403, error: 'Ce message porte le nom d’un autre PC.' }
  }
  if (row?.revoked_at) return { ok: false, status: 403, error: 'Ce PC a été retiré du hub.' }

  return { ok: true, agentId, ownerId: row?.owner_id ?? OWNER_ID, data }
}

export type Target = { ok: true; agentId: string } | { ok: false; status: 404 | 409; error: string }

/** Choisit le PC qui recevra une tâche, uniquement parmi ceux de l'utilisateur. */
export async function resolveTarget(
  db: D1Database,
  ownerId: string,
  wanted: string | null | undefined
): Promise<Target> {
  const { results } = await db
    .prepare('SELECT agent_id FROM agents WHERE owner_id = ? AND revoked_at IS NULL')
    .bind(ownerId)
    .all<{ agent_id: string }>()
  const ids = results.map((r) => r.agent_id)

  if (wanted) {
    return ids.includes(wanted)
      ? { ok: true, agentId: wanted }
      : { ok: false, status: 404, error: 'Ce PC n’est pas enregistré sur ton hub.' }
  }
  if (ids.length === 1) return { ok: true, agentId: ids[0] }
  // Automatisations créées avant la gestion multi-PC : elles visaient toujours ce nom.
  if (ids.includes(LEGACY_AGENT_ID)) return { ok: true, agentId: LEGACY_AGENT_ID }
  return ids.length === 0
    ? { ok: false, status: 409, error: 'Aucun PC enregistré. Connecte d’abord un PC au hub.' }
    : { ok: false, status: 409, error: 'Plusieurs PC sont enregistrés : choisis celui qui doit agir.' }
}

export async function queueTask(
  db: D1Database,
  task: {
    prefix: string
    ownerId: string
    agentId: string
    action: string
    payloadJson: string
    automationId?: string
  }
): Promise<string> {
  const taskId = `${task.prefix}-${crypto.randomUUID().slice(0, 12)}`
  await db
    .prepare(
      `INSERT INTO tasks (task_id, idempotency_key, automation_id, owner_id, agent_id, action, payload_json, status, created_at)
       VALUES (?, ?, ?, ?, ?, ?, ?, 'pending_agent', ?)`
    )
    .bind(
      taskId,
      taskId,
      task.automationId ?? null,
      task.ownerId,
      task.agentId,
      task.action,
      task.payloadJson,
      new Date().toISOString()
    )
    .run()
  return taskId
}
