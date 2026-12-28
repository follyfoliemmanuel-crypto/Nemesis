// Tests du hub : le vrai serveur compilé tourne en local (Miniflare) avec une base vide.
// Aucune connexion à Cloudflare, aucun secret réel.
import assert from 'node:assert/strict'
import { createHmac } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { after, before, beforeEach, test } from 'node:test'
import * as miniflare from 'miniflare'

const root = new URL('../', import.meta.url)
const bundle = readFileSync(new URL('node_modules/.cache/hub-test/index.js', root), 'utf8')
const SHARED = { token: 'jeton-commun-test', secret: 'signature-commune-test' }
const JWT_SECRET = 'session-de-test'
let mf, db

const sign = (body, secret) => createHmac('sha256', secret).update(body).digest('hex')
const b64 = (value) => Buffer.from(JSON.stringify(value)).toString('base64url')
function session(sub = 'owner-1', secret = JWT_SECRET, ttl = 3600) {
  const head = `${b64({ alg: 'HS256', typ: 'JWT' })}.${b64({ sub, email: `${sub}@test`, role: 'owner', exp: Math.floor(Date.now() / 1000) + ttl })}`
  return `${head}.${createHmac('sha256', secret).update(head).digest('base64url')}`
}
async function call(method, path, { body, headers = {} } = {}) {
  const res = await mf.dispatchFetch(`http://hub.test${path}`, { method, headers, body })
  return { status: res.status, data: await res.json().catch(() => null) }
}
const user = (method, path, body, who = session()) =>
  call(method, path, {
    body: body && JSON.stringify(body),
    headers: { Authorization: `Bearer ${who}`, 'Content-Type': 'application/json' },
  })
const send = (path, payload, keys, id = payload.agent_id) => {
  const body = JSON.stringify(payload)
  const headers = { Authorization: `Bearer ${keys.token}`, 'X-Nemesis-Signature': sign(body, keys.secret) }
  if (id) headers['X-Agent-Id'] = id
  return call('POST', path, { body, headers })
}
const beat = (id, keys = SHARED) => send('/api/agent/heartbeat', { agent_id: id, version: '1.3.2', watched_folders: 1 }, keys)
const pending = (id, keys = SHARED) =>
  call('GET', `/api/agent/tasks/pending?agent_id=${id}`, { headers: { Authorization: `Bearer ${keys.token}` } })
const report = (id, task, keys = SHARED, status = 'completed') =>
  send(`/api/agent/tasks/${task}/result`, { task_id: task, status, result: { par: id } }, keys, id)
async function enroll(name, who = session()) {
  const { status, data } = await user('POST', '/api/agents', { name }, who)
  assert.equal(status, 201)
  return { id: data.agent_id, keys: { token: data.token, secret: data.hmac_secret } }
}
const dispatch = (agent_id, who) => user('POST', '/api/tasks/dispatch', { action: 'ping', agent_id }, who)
const row = (sql, ...args) => db.prepare(sql).bind(...args).first()
async function sql(file) {
  const text = readFileSync(new URL(`migrations/${file}`, root), 'utf8').replace(/--.*$/gm, '')
  for (const statement of text.split(';')) if (statement.trim()) await db.prepare(statement).run()
}

before(async () => {
  const options = {
    modules: true,
    script: bundle,
    compatibilityDate: '2025-02-14',
    d1Databases: { DB: 'test' },
    bindings: {
      JWT_SECRET, AGENT_TOKEN: SHARED.token, HMAC_SECRET: SHARED.secret, WEBHOOK_SECRET: 'webhook-test',
      ADMIN_EMAIL: 'proprietaire@test', ADMIN_PASSWORD: 'motdepasse-test',
      ALLOWED_ORIGIN: 'http://localhost:5173', AGENT_ONLINE_TTL_SECONDS: '90',
    },
  }
  // Miniflare 5 a changé la forme de ses réglages et fournit lui-même la conversion.
  mf = new miniflare.Miniflare(miniflare.convertV4MiniflareOptions?.(options) ?? options)
  db = await mf.getD1Database('DB')
  await sql('0001_init.sql')
  // Données d'un hub déjà en service avant la mise à jour de la base.
  await db.prepare(`INSERT INTO agents (agent_id, name, last_seen_at) VALUES ('win-pc-01', 'win-pc-01', '2026-01-01T00:00:00Z')`).run()
  await db.prepare(`INSERT INTO automations (id, name, description, action, created_at) VALUES ('ancienne', 'a', '', 'ping', 'x')`).run()
  await sql('0002_multi_agents.sql')
  assert.equal((await row(`SELECT owner_id FROM automations WHERE id = 'ancienne'`)).owner_id, 'owner-1')
  assert.equal((await row(`SELECT owner_id FROM agents`)).owner_id, 'owner-1')
})
after(() => mf?.dispose())
beforeEach(async () => {
  for (const table of ['tasks', 'automations', 'agents', 'activity_logs']) await db.prepare(`DELETE FROM ${table}`).run()
})

test('sans session, aucune route utilisateur ne répond', async () => {
  const routes = [
    ['GET', '/api/dashboard/summary'], ['GET', '/api/activity'], ['POST', '/api/tasks/dispatch'],
    ['GET', '/api/automations'], ['POST', '/api/automations'], ['PATCH', '/api/automations/x'],
    ['POST', '/api/automations/x/run'], ['DELETE', '/api/automations/x'], ['GET', '/api/agents'],
    ['POST', '/api/agents'], ['POST', '/api/agents/x/keys'], ['POST', '/api/agents/x/revoke'],
    ['GET', '/api/backup/export'], ['GET', '/api/ai/status'], ['POST', '/api/ai/generate-workflow'],
  ]
  for (const [method, path] of routes) {
    for (const token of ['', session('owner-1', 'mauvais-secret'), session('owner-1', JWT_SECRET, -10)]) {
      const { status } = await call(method, path, { headers: { Authorization: `Bearer ${token}` }, body: method === 'GET' ? undefined : '{}' })
      assert.equal(status, 401, `${method} ${path}`)
    }
  }
})

test('connexion : bon mot de passe accepté, mauvais refusé', async () => {
  const login = (password) => call('POST', '/api/auth/login', { body: JSON.stringify({ email: 'proprietaire@test', password }) })
  assert.equal((await login('faux')).status, 401)
  const { data } = await login('motdepasse-test')
  assert.equal((await user('GET', '/api/agents', undefined, data.token)).status, 200)
})

test('un ancien PC continue de marcher avec le jeton commun, sans en-tête de nom', async () => {
  assert.equal((await beat('win-pc-01')).status, 200)
  const { data } = await dispatch(undefined)
  assert.equal(data.agent_id, 'win-pc-01')
  assert.equal((await pending('win-pc-01')).data.tasks[0].task_id, data.task_id)
  assert.equal((await report('win-pc-01', data.task_id)).status, 200)
  assert.equal((await row('SELECT status FROM tasks')).status, 'completed')
})

test('chaque PC enregistré reçoit un identifiant et des clés uniques, absentes de la base', async () => {
  const [a, b] = [await enroll('Bureau'), await enroll('Bureau')]
  assert.notEqual(a.id, b.id)
  assert.notEqual(a.keys.token, b.keys.token)
  assert.equal((await beat(a.id, a.keys)).status, 200)
  const listed = await user('GET', '/api/agents')
  const saved = JSON.stringify([(await db.prepare('SELECT * FROM agents').all()).results, listed.data, (await user('GET', '/api/backup/export')).data])
  for (const key of [a.keys.token, a.keys.secret]) assert.ok(!saved.includes(key))
  assert.ok(!JSON.stringify(listed.data).includes('nonce'))
})

test('chaque PC a son propre état de connexion', async () => {
  const [a, b] = [await enroll('Allumé'), await enroll('Éteint')]
  await beat(a.id, a.keys)
  await beat(b.id, b.keys)
  await db.prepare('UPDATE agents SET last_seen_at = ? WHERE agent_id = ?').bind('2026-01-01T00:00:00Z', b.id).run()
  const { data } = await user('GET', '/api/agents')
  const online = Object.fromEntries(data.agents.map((x) => [x.agent_id, x.online]))
  assert.deepEqual(online, { [a.id]: true, [b.id]: false })
})

test('une tâche va au bon PC, et seul ce PC peut y répondre', async () => {
  const [a, b] = [await enroll('A'), await enroll('B')]
  const { data } = await dispatch(b.id)
  assert.deepEqual((await pending(a.id, a.keys)).data.tasks, [])
  assert.equal((await report(a.id, data.task_id, a.keys)).status, 404)
  assert.equal((await row('SELECT status FROM tasks')).status, 'pending_agent')
  assert.equal((await pending(b.id, b.keys)).data.tasks.length, 1)
  assert.equal((await report(b.id, data.task_id, b.keys)).status, 200)
})

test('un PC ne peut pas se faire passer pour un autre', async () => {
  const [a, b] = [await enroll('A'), await enroll('B')]
  assert.equal((await pending(b.id, a.keys)).status, 401)
  assert.equal((await beat(b.id, a.keys)).status, 401)
  assert.equal((await beat(b.id, SHARED)).status, 401) // jeton commun refusé pour un PC enregistré
  assert.equal((await send('/api/agent/heartbeat', { agent_id: b.id }, a.keys, a.id)).status, 403)
  const mixed = await call('GET', `/api/agent/tasks/pending?agent_id=${b.id}`, { headers: { Authorization: `Bearer ${a.keys.token}`, 'X-Agent-Id': a.id } })
  assert.equal(mixed.status, 403)
})

test('jeton, signature ou message abîmé : refusé sans planter', async () => {
  assert.equal((await beat('pc', { token: 'faux', secret: SHARED.secret })).status, 401)
  assert.equal((await beat('pc', { token: SHARED.token, secret: 'faux' })).status, 401)
  const headers = { Authorization: `Bearer ${SHARED.token}`, 'X-Nemesis-Signature': sign('{coupé', SHARED.secret) }
  assert.equal((await call('POST', '/api/agent/heartbeat', { body: '{coupé', headers })).status, 400)
  assert.equal((await beat("pc'; DROP TABLE agents;--")).status, 400)
})

test('deux utilisateurs sont totalement séparés', async () => {
  const other = session('autre-utilisateur')
  const mine = await enroll('Le mien')
  const theirs = await enroll('Le sien', other)
  const auto = (await user('POST', '/api/automations', { name: 'Tri', action: 'ping', agent_id: mine.id })).data.id
  await dispatch(mine.id)
  await send('/api/agent/logs/batch', { agent_id: mine.id, logs: [{ message: 'privé' }] }, mine.keys)

  assert.equal((await dispatch(mine.id, other)).status, 404)
  for (const [method, path, body] of [
    ['POST', `/api/agents/${mine.id}/revoke`], ['POST', `/api/agents/${mine.id}/keys`],
    ['POST', `/api/automations/${auto}/run`], ['PATCH', `/api/automations/${auto}`, { enabled: false }],
    ['POST', '/api/automations', { name: 'x', action: 'ping', agent_id: mine.id }],
  ]) assert.equal((await user(method, path, body, other)).status, 404, path)
  await user('DELETE', `/api/automations/${auto}`, undefined, other)
  assert.ok(await row('SELECT 1 FROM automations WHERE id = ?', auto))

  assert.deepEqual((await user('GET', '/api/agents', undefined, other)).data.agents.map((a) => a.agent_id), [theirs.id])
  const seen = JSON.stringify([
    (await user('GET', '/api/activity', undefined, other)).data, (await user('GET', '/api/automations', undefined, other)).data,
    (await user('GET', '/api/backup/export', undefined, other)).data, (await user('GET', '/api/dashboard/summary', undefined, other)).data,
  ])
  assert.ok(!seen.includes(mine.id) && !seen.includes('privé'))
  assert.deepEqual((await pending(theirs.id, theirs.keys)).data.tasks, [])
})

test('plusieurs PC : le hub demande lequel, au lieu de deviner', async () => {
  assert.equal((await dispatch(undefined)).status, 409)
  const a = await enroll('A')
  assert.equal((await dispatch(undefined)).data.agent_id, a.id)
  await enroll('B')
  assert.equal((await dispatch(undefined)).status, 409)
  assert.equal((await dispatch('inconnu')).status, 404)
})

test('retirer un PC coupe son accès et ses tâches, pas les autres PC', async () => {
  const [a, b] = [await enroll('A'), await enroll('B')]
  await dispatch(a.id)
  await dispatch(b.id)
  assert.equal((await user('POST', `/api/agents/${a.id}/revoke`)).status, 200)
  assert.equal((await beat(a.id, a.keys)).status, 403)
  assert.equal((await pending(a.id, a.keys)).status, 403)
  assert.equal((await dispatch(a.id)).status, 404)
  assert.equal((await pending(b.id, b.keys)).data.tasks.length, 1)
  assert.equal((await row('SELECT status FROM tasks WHERE agent_id = ?', a.id)).status, 'rejected')
})

test('donner ses propres clés à un ancien PC lui retire le jeton commun', async () => {
  await beat('nemesis-desktop')
  const { data } = await user('POST', '/api/agents/nemesis-desktop/keys')
  assert.equal((await beat('nemesis-desktop')).status, 401)
  assert.equal((await beat('nemesis-desktop', { token: data.token, secret: data.hmac_secret })).status, 200)
  const again = (await user('POST', '/api/agents/nemesis-desktop/keys')).data
  assert.notEqual(again.token, data.token)
  assert.equal((await beat('nemesis-desktop', { token: data.token, secret: data.hmac_secret })).status, 401)
})

test('réponse renvoyée après une coupure : la première est gardée', async () => {
  await beat('pc')
  const { data } = await dispatch('pc')
  await report('pc', data.task_id, SHARED, 'pending_confirmation')
  assert.deepEqual((await pending('pc')).data.tasks, [])
  await report('pc', data.task_id, SHARED, 'completed')
  assert.equal((await report('pc', data.task_id, SHARED, 'failed')).status, 200)
  assert.equal((await row('SELECT status FROM tasks')).status, 'completed')
  assert.equal((await report('pc', data.task_id, SHARED, 'pending_agent')).status, 400)
})

test('planification : bon PC, pas d’empilement, un cas en panne ne bloque pas les autres', async () => {
  const [a, b] = [await enroll('A'), await enroll('B')]
  const add = async (name, agent_id) =>
    (await user('POST', '/api/automations', { name, action: 'ping', cron_expr: '0 * * * *', agent_id })).data.id
  const sansPc = await add('sans PC choisi')
  const pourA = await add('A', a.id)
  const pourB = await add('B', b.id)
  const worker = await mf.getWorker()
  const tick = async () => {
    await worker.scheduled({ cron: '*/5 * * * *' })
    await db.prepare(`UPDATE automations SET last_run_at = NULL`).run()
  }
  await tick()
  await tick()
  const { results } = await db.prepare('SELECT automation_id, agent_id FROM tasks ORDER BY agent_id').all()
  assert.deepEqual(
    Object.fromEntries(results.map((t) => [t.automation_id, t.agent_id])), { [pourA]: a.id, [pourB]: b.id })
  assert.equal(results.length, 2)
  assert.equal((await user('POST', `/api/automations/${sansPc}/run`)).status, 409)
  assert.equal((await user('PATCH', `/api/automations/${sansPc}`, { agent_id: b.id })).status, 200)
  assert.equal((await user('POST', `/api/automations/${sansPc}/run`)).data.agent_id, b.id)
  assert.equal((await row('SELECT enabled FROM automations WHERE id = ?', sansPc)).enabled, 1)
})

test('webhook : secret exigé, tâche envoyée au PC de l’automatisation', async () => {
  const [a] = [await enroll('A'), await enroll('B')]
  const { data } = await user('POST', '/api/automations', { name: 'W', action: 'ping', agent_id: a.id })
  const hook = (secret) => call('POST', `/api/webhooks/activepieces/${data.id}`, { headers: { 'X-Webhook-Secret': secret } })
  assert.equal((await hook('faux')).status, 401)
  assert.equal((await hook('webhook-test')).status, 200)
  assert.equal((await row('SELECT agent_id FROM tasks')).agent_id, a.id)
})
