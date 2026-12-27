import { useEffect, useState } from 'react'
import {
  Bot,
  BrainCircuit,
  CheckCircle2,
  Cpu,
  Eraser,
  KeyRound,
  Lock,
  Save,
  ShieldCheck,
  Sparkles,
  Wifi,
  WifiOff,
} from 'lucide-react'
import { call } from '../lib/bridge'
import { errMessage, useApp } from '../lib/app-context'
import { formatDateTime } from '../lib/format'
import type { AiStatus } from '../types'
import { Alert, Badge, Button, Card, CardTitle, EmptyState, SwitchRow, Toggle } from '../components/ui'

const REASON_LABELS: Record<string, string> = {
  no_provider: "Aucun fournisseur IA n'est activé sur cet ordinateur.",
  disabled: 'Le service IA est temporairement désactivé.',
  permission_denied: 'Les permissions « Services IA externes » et « Accès réseau » ne sont pas accordées.',
  offline: 'Aucune connexion Internet : le fournisseur IA distant est indisponible.',
  quota_exceeded: "La limite quotidienne d'utilisation de l'IA est atteinte.",
}

export function AIPage() {
  const { boot, refresh, notify, navigate } = useApp()
  const ai: AiStatus = boot.ai
  const [consent, setConsent] = useState(ai.consent_acknowledged)
  const [memoryEnabled, setMemoryEnabled] = useState(ai.memory_enabled)
  const [saving, setSaving] = useState(false)
  const [clearing, setClearing] = useState(false)

  useEffect(() => {
    setConsent(ai.consent_acknowledged)
    setMemoryEnabled(ai.memory_enabled)
  }, [ai.consent_acknowledged, ai.memory_enabled])

  const configured = ai.provider !== 'none' && ai.provider !== '' && Boolean(ai.provider)
  const changed = consent !== ai.consent_acknowledged || memoryEnabled !== ai.memory_enabled

  const savePreferences = async () => {
    setSaving(true)
    try {
      await call('ai_set_preferences', { consent, memory_enabled: memoryEnabled })
      notify('success', 'Préférences IA personnelles enregistrées.')
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setSaving(false)
    }
  }

  const clearMemory = async () => {
    setClearing(true)
    try {
      await call('ai_clear_memory')
      notify('success', 'Mémoire locale des conversations effacée.')
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setClearing(false)
    }
  }

  const statusHint = !configured
    ? "Aucune IA n'est configurée sur cet ordinateur."
    : ai.available
      ? ai.external
        ? 'Service IA distant prêt (après consentement).'
        : 'Modèle local prêt.'
      : REASON_LABELS[ai.reason || ''] || ai.message || "L'IA n'est pas disponible pour le moment."

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div className="xl:col-span-8 space-y-4">
          <Card>
            <CardTitle
              title="Intelligence artificielle"
              subtitle="L'IA de NEMESIS est configurée une fois pour toutes par l’espace admin. Vous en profitez pleinement sans jamais saisir de clé ni de paramètre technique."
              icon={BrainCircuit}
              action={
                <Badge tone={!configured ? 'neutral' : ai.available ? 'success' : 'warning'}>
                  {!configured ? 'Non configurée' : ai.available ? 'Disponible' : 'Indisponible'}
                </Badge>
              }
            />
            <div className="space-y-3">
              <div
                className="rounded-2xl p-4"
                style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}
              >
                <div className="flex items-start gap-3">
                  <span
                    className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl"
                    style={{
                      background: configured ? 'var(--gradient-brand)' : 'var(--bg-surface)',
                      color: configured ? '#fff' : 'var(--text-secondary)',
                    }}
                  >
                    {configured ? <Sparkles size={18} /> : <Cpu size={18} />}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-[14px] font-semibold" style={{ color: 'var(--text-primary)' }}>
                        {configured ? ai.provider_label : 'Aucune IA active (mode local)'}
                      </span>
                      {configured && (
                        <Badge tone={ai.external ? 'warning' : 'success'}>
                          {ai.external ? 'Fournisseur distant' : 'Modèle local'}
                        </Badge>
                      )}
                    </div>
                    <p className="text-[12px] mt-1 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                      {statusHint}
                    </p>
                  </div>
                </div>
              </div>

              {!ai.available && (
                <Alert tone={configured ? 'warning' : 'info'} title={configured ? 'IA indisponible' : 'IA non configurée'}>
                  {ai.message || statusHint}{' '}
                  {configured
                    ? 'Le mode local (tri, règles, rapports, surveillance) reste entièrement fonctionnel. Si le problème persiste, contactez le propriétaire de l’installation (espace admin).'
                    : 'Le tri, la surveillance, les règles et les rapports fonctionnent sans IA. Le propriétaire de l’installation peut activer un fournisseur dans l’espace admin.'}
                </Alert>
              )}

              {configured && ai.external && (
                <>
                  <Alert tone="warning" title="Données transmises au fournisseur distant">
                    {ai.disclosure ||
                      "En utilisant l'intelligence artificielle, le texte de vos messages est transmis au fournisseur configuré. NEMESIS n'envoie jamais vos fichiers automatiquement."}
                  </Alert>
                  <div
                    className="flex items-start gap-3 rounded-xl px-3.5 py-3"
                    style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}
                  >
                    <div className="mt-0.5">
                      <Toggle checked={consent} onChange={setConsent} label="Consentement IA distante" />
                    </div>
                    <div className="text-[12px] leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                      <strong style={{ color: 'var(--text-primary)' }}>Consentement explicite.</strong> J'ai lu la notice ci-dessus et j'accepte
                      que mes messages soient transmis à {ai.provider_label}. Aucun fichier de mon PC n'est envoyé automatiquement. Je peux
                      retirer ce consentement à tout moment.
                    </div>
                  </div>
                </>
              )}

              {configured && !ai.external && (
                <Alert tone="success" title="Traitement local">
                  Le modèle d'intelligence artificielle fonctionne localement sur ce PC : aucune donnée ne quitte la machine.
                </Alert>
              )}
            </div>
          </Card>

          <Card>
            <CardTitle
              title="Mes préférences IA"
              subtitle="Ces réglages sont propres à votre profil local. Ils ne modifient jamais la configuration technique gérée par l’espace admin."
              icon={Save}
            />
            <div className="divide-y" style={{ borderColor: 'var(--border-subtle)' }}>
              <SwitchRow
                title="Conserver l'historique des échanges avec l'IA"
                description="L'historique reste stocké uniquement dans la base locale NEMESIS de votre profil. Vous pouvez l'effacer à tout moment."
                checked={memoryEnabled}
                onChange={setMemoryEnabled}
              />
            </div>
            <div className="flex flex-wrap items-center gap-2 mt-3">
              <Button variant="primary" icon={Save} loading={saving} disabled={!changed} onClick={() => void savePreferences()}>
                Enregistrer mes préférences
              </Button>
              {!changed && <span className="hint">Aucune modification en attente.</span>}
            </div>
          </Card>

          <Card>
            <CardTitle
              title="Mémoire locale des conversations"
              subtitle="Les messages mémorisés ne sont jamais stockés ailleurs que dans votre base locale."
              icon={BrainCircuit}
              action={
                <Button
                  variant="ghost"
                  size="sm"
                  icon={Eraser}
                  loading={clearing}
                  disabled={!ai.memory_enabled && ai.history.length === 0}
                  onClick={() => void clearMemory()}
                >
                  Effacer la mémoire IA
                </Button>
              }
            />
            <div className="hint mb-3">{ai.history.length} message(s) mémorisé(s).</div>
            {ai.history.length === 0 ? (
              <EmptyState
                icon={Sparkles}
                title="Aucune conversation mémorisée"
                description="Discutez avec l'assistant NEMESIS : si la mémoire est activée, vos échanges apparaîtront ici."
                action={
                  <Button size="sm" icon={Bot} onClick={() => navigate('assistant')}>
                    Ouvrir l'assistant
                  </Button>
                }
              />
            ) : (
              <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
                {ai.history.slice(-20).map((message, index) => (
                  <div
                    key={`${message.created_at || 'msg'}-${index}`}
                    className="rounded-xl px-3 py-2"
                    style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}
                  >
                    <div className="flex items-center justify-between gap-2 text-[11px]" style={{ color: 'var(--text-muted)' }}>
                      <span className="font-semibold uppercase tracking-wide">
                        {message.role === 'user' ? 'Vous' : boot.config.assistant_name}
                      </span>
                      <span>{message.created_at ? formatDateTime(message.created_at) : ''}</span>
                    </div>
                    <div className="text-[12px] mt-1 whitespace-pre-wrap" style={{ color: 'var(--text-primary)' }}>
                      {message.content}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>

        <div className="xl:col-span-4 space-y-4">
          <Card>
            <CardTitle title="État actuel" subtitle="Ce que NEMESIS utilise en ce moment." icon={ShieldCheck} />
            <div className="space-y-2.5">
              <div className="rounded-xl px-3.5 py-3" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                <div className="text-[11px] uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Service IA</div>
                <div className="text-[14px] font-semibold mt-0.5" style={{ color: 'var(--text-primary)' }}>
                  {configured ? ai.provider_label : 'Aucun'}
                </div>
                <div className="text-[11.5px] mt-0.5" style={{ color: 'var(--text-secondary)' }}>
                  {configured ? (ai.external ? 'Fournisseur distant' : 'Modèle local (aucune donnée envoyée)') : 'Mode local sans IA'}
                </div>
              </div>
              <div className="flex items-center justify-between text-[12.5px]">
                <span style={{ color: 'var(--text-secondary)' }}>Disponibilité</span>
                <Badge tone={ai.available ? 'success' : 'warning'} icon={ai.available ? CheckCircle2 : undefined}>
                  {ai.available ? 'Prête' : 'Non disponible'}
                </Badge>
              </div>
              <div className="flex items-center justify-between text-[12.5px]">
                <span style={{ color: 'var(--text-secondary)' }}>Consentement transmission</span>
                <Badge tone={!ai.external || ai.consent_acknowledged ? 'success' : 'warning'}>
                  {!ai.external ? 'Sans objet' : ai.consent_acknowledged ? 'Donné' : 'Requis'}
                </Badge>
              </div>
              <div className="flex items-center justify-between text-[12.5px]">
                <span style={{ color: 'var(--text-secondary)' }}>Permission IA externe</span>
                <Badge tone={ai.permission_mode === 'allowed' ? 'success' : ai.permission_mode === 'confirm' ? 'warning' : 'danger'}>
                  {ai.permission_mode === 'allowed' ? 'Autorisée' : ai.permission_mode === 'confirm' ? 'Confirmation' : 'Refusée'}
                </Badge>
              </div>
              <div className="flex items-center justify-between text-[12.5px]">
                <span style={{ color: 'var(--text-secondary)' }}>Connexion Internet</span>
                <Badge tone={ai.network.online ? 'info' : 'neutral'} icon={ai.network.online ? Wifi : WifiOff}>
                  {ai.network.online ? 'Disponible' : 'Hors ligne'}
                </Badge>
              </div>
              <div className="flex items-center justify-between text-[12.5px]">
                <span style={{ color: 'var(--text-secondary)' }}>Mémoire locale</span>
                <Badge tone={ai.memory_enabled ? 'violet' : 'neutral'}>{ai.memory_enabled ? 'Activée' : 'Désactivée'}</Badge>
              </div>
            </div>
            <div className="mt-4 space-y-2">
              <Button className="w-full" icon={Bot} onClick={() => navigate('assistant')}>
                Ouvrir l'assistant
              </Button>
              <Button className="w-full" variant="ghost" icon={ShieldCheck} onClick={() => navigate('permissions')}>
                Gérer mes permissions
              </Button>
            </div>
          </Card>

          <Card>
            <CardTitle title="Protection de vos données" subtitle="Principes appliqués par NEMESIS." icon={KeyRound} />
            <ul className="space-y-3 text-[12.5px] leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
              <li className="flex gap-2.5">
                <Lock size={15} className="shrink-0 mt-0.5" style={{ color: 'var(--success)' }} />
                <span>
                  Les clés et réglages techniques sont gérés exclusivement par le propriétaire dans l’espace admin, protégé par mot de passe et
                  double authentification. Ils ne sont jamais exposés à cette interface.
                </span>
              </li>
              <li className="flex gap-2.5">
                <ShieldCheck size={15} className="shrink-0 mt-0.5" style={{ color: 'var(--success)' }} />
                <span>Aucun fichier n'est envoyé automatiquement à un fournisseur d'IA. Seuls les textes que vous tapez dans l'assistant sont transmis, après confirmation.</span>
              </li>
              <li className="flex gap-2.5">
                <ShieldCheck size={15} className="shrink-0 mt-0.5" style={{ color: 'var(--success)' }} />
                <span>Un modèle local (Ollama) fonctionne sur 127.0.0.1 sans compte ni Internet : aucune donnée ne quitte ce PC.</span>
              </li>
              <li className="flex gap-2.5">
                <ShieldCheck size={15} className="shrink-0 mt-0.5" style={{ color: 'var(--success)' }} />
                <span>Les fournisseurs distants exigent votre consentement explicite ainsi que les permissions « Services IA externes » et « Accès réseau ».</span>
              </li>
            </ul>
          </Card>
        </div>
      </div>
    </div>
  )
}
