import { useEffect, useMemo, useRef, useState } from 'react'
import { Bot, BrainCircuit, Eraser, Send, Settings, ShieldAlert, Sparkles, User } from 'lucide-react'
import { call } from '../lib/bridge'
import { errMessage, useApp } from '../lib/app-context'
import { formatTime } from '../lib/format'
import type { AiStatus } from '../types'
import { Alert, Badge, Button, Card, CardTitle, EmptyState, Toggle } from '../components/ui'

interface ChatItem {
  role: 'user' | 'assistant'
  content: string
  created_at?: string
}

const SUGGESTIONS = [
  "Explique-moi comment NEMESIS protège mes fichiers.",
  "Quelles données sont envoyées à un fournisseur IA distant ?",
  "Propose-moi une règle pour classer mes PDF par date.",
]

export function AssistantPage() {
  const { boot, refresh, notify, navigate } = useApp()
  const ai: AiStatus = boot.ai
  const [messages, setMessages] = useState<ChatItem[]>(() =>
    (ai.history || []).filter((m) => m.role === 'user' || m.role === 'assistant').map((m) => ({ role: m.role as 'user' | 'assistant', content: m.content, created_at: m.created_at }))
  )
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [consent, setConsent] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const scrollRef = useRef<HTMLDivElement | null>(null)

  const enabled = ai.provider !== 'none'
  const external = ai.external
  const permissionBlocked = external && ai.permission_mode !== 'allowed'
  const offline = external && !ai.network.online
  const canSend = enabled && ai.available && !permissionBlocked && (!external || consent) && input.trim().length > 0 && !sending

  useEffect(() => {
    const el = scrollRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [messages, sending])

  const statusHint = useMemo(() => {
    if (!enabled) return 'IA désactivée'
    if (!ai.consent_acknowledged) return 'Consentement requis'
    if (ai.needs_key && !ai.has_key) return 'Clé API manquante'
    if (!ai.available) return 'À configurer'
    return external ? 'Fournisseur distant prêt' : 'Modèle local prêt'
  }, [ai, enabled, external])

  const send = async (textOverride?: string) => {
    const text = (textOverride ?? input).trim()
    if (!text || sending) return
    if (!canSend && !textOverride) return
    if (external && !consent) {
      notify('warning', "Cochez l'autorisation d'envoi au fournisseur distant avant de continuer.")
      return
    }
    if (external && permissionBlocked) {
      notify('warning', "Autorisez « Services IA externes » dans la page Permissions.")
      return
    }
    setError(null)
    setInput('')
    const history = messages.slice(-12).map((m) => ({ role: m.role, content: m.content }))
    setMessages((prev) => [...prev, { role: 'user', content: text, created_at: new Date().toISOString() }])
    setSending(true)
    try {
      const res = await call<{ provider: string; enabled: boolean; content: string }>(
        'ai_chat',
        text,
        history,
        true
      )
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', content: res.content, created_at: new Date().toISOString() },
      ])
      if (!res.enabled) {
        setError("L'IA est désactivée : NEMESIS fonctionne en mode local sans intelligence artificielle.")
      }
    } catch (e) {
      const msg = errMessage(e)
      setError(msg)
      setMessages((prev) => prev.slice(0, -1))
      setInput(text)
      notify('error', msg)
    } finally {
      setSending(false)
    }
  }

  const clearConversation = async () => {
    setMessages([])
    setError(null)
    if (ai.memory_enabled) {
      try {
        await call('ai_clear_memory')
        notify('success', 'Conversation et mémoire IA effacées.')
        await refresh()
      } catch (e) {
        notify('error', errMessage(e))
      }
    } else {
      notify('info', 'Conversation effacée de cet écran (aucune mémoire locale activée).')
    }
  }

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
      <div className="xl:col-span-8 flex flex-col min-h-[560px]">
        <Card padded={false} className="flex flex-col flex-1 overflow-hidden">
          <div className="flex items-center justify-between gap-3 px-5 py-4" style={{ borderBottom: '1px solid var(--border-subtle)' }}>
            <div className="flex items-center gap-3 min-w-0">
              <span
                className="flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl"
                style={{ background: 'var(--gradient-brand)', color: '#fff', boxShadow: 'var(--shadow-glow)' }}
              >
                <Bot size={20} />
              </span>
              <div className="min-w-0">
                <div className="text-sm font-semibold flex items-center gap-2" style={{ color: 'var(--text-primary)' }}>
                  {boot.config.assistant_name}
                  <Badge tone={enabled && ai.available ? 'success' : 'neutral'}>{statusHint}</Badge>
                </div>
                <div className="text-[11.5px] truncate" style={{ color: 'var(--text-secondary)' }}>
                  {enabled ? `${ai.provider_label} · ${ai.model || 'modèle non défini'}` : 'Assistant local — IA non configurée'}
                </div>
              </div>
            </div>
            <Button size="sm" variant="ghost" icon={Eraser} onClick={clearConversation} disabled={!messages.length && !ai.memory_enabled}>
              Effacer
            </Button>
          </div>

          <div ref={scrollRef} className="flex-1 overflow-y-auto px-5 py-5" style={{ minHeight: 320, maxHeight: 'calc(100vh - 330px)' }}>
            {messages.length === 0 ? (
              <div className="h-full flex flex-col items-center justify-center text-center py-8">
                <img src="./logo.png" alt="" className="h-16 w-16 object-contain robot-glow mb-3" />
                <div className="text-sm font-semibold" style={{ color: 'var(--text-primary)' }}>
                  Comment puis-je vous aider ?
                </div>
                <p className="text-xs mt-1.5 max-w-md leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                  {enabled
                    ? external
                      ? 'Vos messages ne sont envoyés au fournisseur choisi que lorsque vous le confirmez explicitement. Vos fichiers ne sont jamais transmis automatiquement.'
                      : 'Votre modèle local Ollama répond sans quitter ce PC.'
                    : 'Activez un fournisseur IA (Ollama local ou service distant) dans la page Intelligence artificielle pour discuter avec NEMESIS.'}
                </p>
                {enabled && (
                  <div className="flex flex-wrap justify-center gap-2 mt-4 max-w-lg">
                    {SUGGESTIONS.map((suggestion) => (
                      <button
                        key={suggestion}
                        type="button"
                        onClick={() => { setInput(suggestion) }}
                        className="text-left text-[12px] rounded-xl px-3 py-2 transition-colors"
                        style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)', color: 'var(--text-secondary)', cursor: 'pointer' }}
                      >
                        {suggestion}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              <div className="space-y-4">
                {messages.map((message, index) => (
                  <div key={`${message.role}-${index}`} className={`flex items-start gap-3 ${message.role === 'user' ? 'flex-row-reverse' : ''}`}>
                    <span
                      className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl"
                      style={{
                        background: message.role === 'user' ? 'var(--bg-elevated)' : 'var(--gradient-brand)',
                        color: message.role === 'user' ? 'var(--text-secondary)' : '#fff',
                      }}
                    >
                      {message.role === 'user' ? <User size={15} /> : <Bot size={15} />}
                    </span>
                    <div className={`max-w-[80%] ${message.role === 'user' ? 'text-right' : ''}`}>
                      <div
                        className="rounded-2xl px-4 py-2.5 text-[13px] leading-relaxed whitespace-pre-wrap text-left"
                        style={{
                          background: message.role === 'user' ? 'var(--gradient-brand)' : 'var(--bg-elevated)',
                          color: message.role === 'user' ? '#fff' : 'var(--text-primary)',
                          border: message.role === 'user' ? 'none' : '1px solid var(--border-subtle)',
                        }}
                      >
                        {message.content}
                      </div>
                      {message.created_at && (
                        <div className="text-[10.5px] mt-1 px-1" style={{ color: 'var(--text-muted)' }}>
                          {formatTime(message.created_at)}
                        </div>
                      )}
                    </div>
                  </div>
                ))}
                {sending && (
                  <div className="flex items-center gap-3">
                    <span className="flex h-8 w-8 items-center justify-center rounded-xl" style={{ background: 'var(--gradient-brand)', color: '#fff' }}>
                      <Bot size={15} />
                    </span>
                    <div className="rounded-2xl px-4 py-3" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                      <span className="flex gap-1">
                        <span className="h-1.5 w-1.5 rounded-full pulse-soft" style={{ background: 'var(--accent)' }} />
                        <span className="h-1.5 w-1.5 rounded-full pulse-soft" style={{ background: 'var(--accent)', animationDelay: '0.2s' }} />
                        <span className="h-1.5 w-1.5 rounded-full pulse-soft" style={{ background: 'var(--accent)', animationDelay: '0.4s' }} />
                      </span>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>

          <div className="px-5 py-4" style={{ borderTop: '1px solid var(--border-subtle)' }}>
            {error && (
              <div className="mb-3">
                <Alert tone="warning" title="Information">{error}</Alert>
              </div>
            )}
            {!enabled ? (
              <div className="flex flex-col sm:flex-row items-center justify-between gap-3 rounded-xl px-4 py-3" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                <div className="text-xs" style={{ color: 'var(--text-secondary)' }}>
                  L'IA est désactivée. Le mode local reste entièrement fonctionnel sans elle.
                </div>
                <Button variant="primary" icon={Sparkles} onClick={() => navigate('ai')}>
                  Configurer l'IA
                </Button>
              </div>
            ) : (
              <>
                {external && (
                  <label className="flex items-start gap-2.5 mb-3 cursor-pointer select-none">
                    <div className="mt-0.5">
                      <Toggle checked={consent} onChange={setConsent} label="Autoriser l'envoi au fournisseur distant" />
                    </div>
                    <span className="text-[12px] leading-snug" style={{ color: 'var(--text-secondary)' }}>
                      J'accepte que ce message (et les précédents de la conversation) soit envoyé à{' '}
                      <strong style={{ color: 'var(--text-primary)' }}>{ai.provider_label}</strong>. Aucun fichier n'est transmis automatiquement.
                    </span>
                  </label>
                )}
                <div className="flex items-end gap-2">
                  <textarea
                    className="textarea resize-none"
                    rows={2}
                    placeholder={enabled ? `Écrivez à ${boot.config.assistant_name}…` : "L'IA est désactivée"}
                    value={input}
                    onChange={(event) => setInput(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === 'Enter' && !event.shiftKey) {
                        event.preventDefault()
                        void send()
                      }
                    }}
                    disabled={sending}
                    maxLength={8000}
                  />
                  <Button variant="primary" icon={Send} loading={sending} disabled={!canSend} onClick={() => void send()}>
                    Envoyer
                  </Button>
                </div>
                <div className="hint mt-2">
                  Entrée pour envoyer · Maj+Entrée pour un retour à la ligne · {ai.memory_enabled ? 'Mémoire locale activée' : 'Sans mémoire locale'}
                </div>
              </>
            )}
          </div>
        </Card>
      </div>

      <div className="xl:col-span-4 space-y-4">
        <Card>
          <CardTitle title="Confidentialité & IA" subtitle="Ce qui est partagé, et seulement quand vous le décidez." icon={ShieldAlert} />
          <div className="space-y-3">
            {external ? (
              <Alert tone={ai.permission_mode === 'allowed' ? 'warning' : 'info'} title="Données transmises au fournisseur distant">
                {ai.disclosure}
              </Alert>
            ) : enabled ? (
              <Alert tone="success" title="Modèle local Ollama">
                Les messages sont traités sur votre machine via {ai.ollama_url}. Aucune donnée ne quitte ce PC.
              </Alert>
            ) : (
              <Alert tone="success" title="Aucune IA active">
                Aucune requête n'est effectuée. NEMESIS fonctionne localement pour le tri, les règles, les rapports PDF/Excel et la surveillance des dossiers.
              </Alert>
            )}
            <div className="space-y-2 text-[12.5px]" style={{ color: 'var(--text-secondary)' }}>
              <div className="flex items-center justify-between gap-2">
                <span>Permission « Services IA externes »</span>
                <Badge tone={ai.permission_mode === 'allowed' ? 'success' : ai.permission_mode === 'confirm' ? 'warning' : 'danger'}>
                  {ai.permission_mode === 'allowed' ? 'Autorisée' : ai.permission_mode === 'confirm' ? 'Confirmation' : 'Refusée'}
                </Badge>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span>Connexion Internet</span>
                <Badge tone={ai.network.online ? 'info' : 'neutral'}>{ai.network.online ? 'Disponible' : 'Hors ligne'}</Badge>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span>Mémoire locale des conversations</span>
                <Badge tone={ai.memory_enabled ? 'violet' : 'neutral'}>{ai.memory_enabled ? 'Activée' : 'Désactivée'}</Badge>
              </div>
              {ai.needs_key && (
                <div className="flex items-center justify-between gap-2">
                  <span>Clé API (chiffrée DPAPI)</span>
                  <Badge tone={ai.has_key ? 'success' : 'warning'}>{ai.has_key ? 'Enregistrée' : 'Absente'}</Badge>
                </div>
              )}
            </div>
            {offline && external && (
              <Alert tone="info" title="Hors ligne">
                Le fournisseur distant est indisponible pour le moment. Le mode local reste pleinement fonctionnel.
              </Alert>
            )}
            {permissionBlocked && external && (
              <Alert tone="warning" title="Permission refusée">
                Autorisez « Services IA externes » et « Accès réseau » dans la page Permissions pour utiliser ce fournisseur.
              </Alert>
            )}
            <div className="flex flex-wrap gap-2">
              <Button icon={Settings} onClick={() => navigate('ai')}>Configurer l'IA</Button>
              <Button variant="ghost" icon={BrainCircuit} onClick={() => navigate('permissions')}>Voir les permissions</Button>
            </div>
          </div>
        </Card>

        <Card>
          <CardTitle title="Ce que l'assistant peut faire" subtitle="Sans IA, NEMESIS automatise déjà vos tâches locales." icon={Sparkles} />
          <ul className="space-y-2.5 text-[12.5px]" style={{ color: 'var(--text-secondary)' }}>
            <li>• Surveiller vos dossiers et appliquer vos règles locales.</li>
            <li>• Trier, renommer et déplacer des fichiers avec confirmation et annulation.</li>
            <li>• Analyser des PDF et classeurs Excel pour produire des rapports.</li>
            <li>• Générer des brouillons de règles (avec IA) puis les valider avant enregistrement.</li>
          </ul>
          <div className="mt-4">
            <Button size="sm" icon={Sparkles} onClick={() => navigate('workflows')}>Créer un workflow</Button>
          </div>
        </Card>
      </div>
    </div>
  )
}
