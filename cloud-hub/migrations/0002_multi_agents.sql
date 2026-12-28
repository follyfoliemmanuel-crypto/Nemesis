-- Plusieurs PC par utilisateur. Ajouts seulement : l'ancienne version du serveur continue de fonctionner
-- avec cette base. À exécuter UNE fois, AVANT de déployer la nouvelle version (npm run db:multi:remote).

ALTER TABLE agents ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'owner-1';
ALTER TABLE agents ADD COLUMN key_nonce TEXT;  -- NULL : ancien PC, qui utilise le jeton commun
ALTER TABLE agents ADD COLUMN revoked_at TEXT;
ALTER TABLE agents ADD COLUMN created_at TEXT;

ALTER TABLE automations ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'owner-1';
ALTER TABLE automations ADD COLUMN agent_id TEXT; -- NULL : PC choisi automatiquement

ALTER TABLE tasks ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'owner-1';
ALTER TABLE activity_logs ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'owner-1';

CREATE INDEX IF NOT EXISTS idx_agents_owner ON agents (owner_id);
CREATE INDEX IF NOT EXISTS idx_tasks_owner ON tasks (owner_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_logs_owner ON activity_logs (owner_id, id DESC);
