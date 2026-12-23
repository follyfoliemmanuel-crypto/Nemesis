import { useEffect, useState } from 'react'
import {
  Bot,
  BrainCircuit,
  CheckCircle2,
  Cpu,
  Eraser,
  Eye,
  EyeOff,
  KeyRound,
  Save,
  ShieldCheck,
  Sparkles,
  Trash2,
  Wifi,
  WifiOff,
  XCircle,
} from 'lucide-react'
import { call } from '../lib/bridge'
import { errMessage, useApp } from '../lib/app-context'
import { formatDateTime } from '../lib/format'
import type { AiStatus } from '../types'
import { Alert, Badge, Button, Card, CardTitle, EmptyState, Field, SwitchRow, Toggle } from '../components/ui'
import { cn } from '../lib/cn'

const DISCLOSURE_DEFAULT =
  "En activant un fournisseur IA distant, le texte de vos messages est transmis au fournisseur choisi. NEMESIS n'envoie jamais vos fichiers automatiquement."

export function AIPage() {
  const { boot, refresh, notify, navigate } = useApp()
  const ai: AiStatus = boot.ai
  const [provider, setProvider] = useState(ai.provider)
  const [model, setModel] = useState(ai.model)
  const [ollamaUrl, setOllamaUrl] = useState(ai.ollama_url)
  const [apiKey, setApiKey] = useState('')
  const [showKey, setShowKey] = useState(false)
  const [consent, setConsent] = useState(ai.consent_acknowledged)
  const [memoryEnabled, setMemoryEnabled] = useState(ai.memory_enabled)
  const [saving, setSaving] = useState(false)
  const [probing, setProbing] = useState(false)
  const [probeResult, setProbeResult] = useState<{ ok: boolean; message: string; models?: string[] } | null>(null)
  const [clearing, setClearing] = useState(false)

  useEffect(() => {
    setProvider(ai.provider)
    setModel(ai.model)
    setOllamaUrl(ai.ollama_url)
    setConsent(ai.consent_acknowledged)
    setMemoryEnabled(ai.memory_enabled)
  }, [ai.provider, ai.model, ai.ollama_url, ai.consent_acknowledged, ai.memory_enabled])

  const info = ai.providers.find((p) => p.id === provider) || ai.providers[0]
  const savedInfo = ai.providers.find((p) => p.id === ai.provider) || ai.providers[0]
  const effectiveHasKey = provider === ai.provider && ai.has_key
  const external = info.external
  const changed = provider !== ai.provider || model !== ai.model || ollamaUrl !== ai.ollama_url || consent !== ai.consent_acknowledged || memoryEnabled !== ai.memory_enabled || apiKey.trim().length > 0

  const save = async () => {
    if (external) {
      if (!consent) {
        notify('warning', "Vous devez lire et accepter la notice de transmission de données avant d'activer un fournisseur distant.")
        return
      }
      if (info.needs_key && !effectiveHasKey && !apiKey.trim()) {
        notify('warning', 'Saisissez votre clé API pour ce fournisseur.')
        return
      }
    }
    setSaving(true)
    setProbeResult(null)
    try {
      const payload: Record<string, unknown> = {
        provider,
        model: provider === 'none' ? '' : model.trim() || info.default_model,
        memory_enabled: memoryEnabled,
      }
      if (apiKey.trim()) payload.api_key = apiKey.trim()
      if (provider === 'ollama') {
        payload.ollama_url = ollamaUrl
      } else if (external) {
        payload.consent = consent
      }
      await call('ai_configure', payload)
      setApiKey('')
      notify(
        'success',
        provider === 'none'
          ? 'IA désactivée : NEMESIS reste en mode local sans IA.'
          : `Fournisseur « ${info.label} » enregistré.`
      )
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setSaving(false)
    }
  }

  const probe = async () => {
    setProbing(true)
    setProbeResult(null)
    try {
      const result = await call<{ ok: boolean; message: string; models?: string[] }>('ai_probe', null)
      setProbeResult(result)
      notify(result.ok ? 'success' : 'warning', result.message)
    } catch (e) {
      const msg = errMessage(e)
      setProbeResult({ ok: false, message: msg })
      notify('error', msg)
    } finally {
      setProbing(false)
    }
  }

  const deleteKey = async () => {
    setClearing(true)
    try {
      await call('ai_configure', { provider: ai.provider, api_key: '' })
      notify('success', 'Clé API supprimée du coffre chiffré.')
      setApiKey('')
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setClearing(false)
    }
  }

  const clearMemory = async () => {
    try {
      await call('ai_clear_memory')
      notify('success', 'Mémoire locale des conversations effacée.')
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    }
  }

  const providerIcon = (id: string) => (id === 'none' ? Cpu : id === 'ollama' ? Bot : Sparkles)

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div className="xl:col-span-8 space-y-4">
          <Card>
            <CardTitle
              title="Intelligence artificielle modulaire"
              subtitle="Aucune IA n'est active par défaut. Choisissez « Aucune » pour un fonctionnement 100 % local, ou un fournisseur en connaissance de cause."
              icon={BrainCircuit}
              action={
                <Badge tone={ai.provider === 'none' ? 'neutral' : ai.available ? 'success' : 'warning'}>
                  {ai.provider === 'none' ? 'Désactivée' : ai.available ? 'Configurée' : 'À compléter'}
                </Badge>
              }
            />
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {ai.providers.map((item) => {
                const Icon = providerIcon(item.id)
                const active = provider === item.id
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => {
                      setProvider(item.id)
                      setModel(item.id === ai.provider ? ai.model : '')
                      setProbeResult(null)
                      if (item.external) setConsent(false)
                    }}
                    className="text-left rounded-2xl p-4 transition-all"
                    style={{
                      background: active ? 'var(--accent-soft)' : 'var(--bg-elevated)',
                      border: `1px solid ${active ? 'color-mix(in srgb, var(--accent) 44%, transparent)' : 'var(--border-subtle)'}`,
                      cursor: 'pointer',
                    }}
                  >
                    <div className="flex items-start gap-3">
                      <span
                        className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl"
                        style={{
                          background: active ? 'var(--gradient-brand)' : 'var(--bg-surface)',
                          color: active ? '#fff' : 'var(--text-secondary)',
                        }}
                      >
                        <Icon size={17} />
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-[13.5px] font-semibold" style={{ color: 'var(--text-primary)' }}>{item.label}</span>
                          <Badge tone={item.external ? 'warning' : item.id === 'none' ? 'neutral' : 'success'}>
                            {item.external ? 'Distant' : item.id === 'ollama' ? 'Local' : 'Aucun réseau'}
                          </Badge>
                        </div>
                        <p className="text-[11.5px] mt-1 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                          {item.description}
                        </p>
                      </div>
                    </div>
                  </button>
                )
              })}
            </div>
          </Card>

          <Card>
            <CardTitle
              title="Configuration du fournisseur sélectionné"
              subtitle={provider === 'none' ? 'Aucun paramètre requis : le mode local est complet sans IA.' : info.description}
              icon={Sparkles}
            />
            {provider === 'none' ? (
              <div className="space-y-3">
                <Alert tone="success" title="Mode local sans IA">
                  Le tri, la surveillance, les règles, les rapports PDF/Excel et les notifications fonctionnent sans aucune IA.
                  Vous pourrez en activer une plus tard si vous le souhaitez.
                </Alert>
                <Button variant="primary" icon={Save} loading={saving} disabled={!changed} onClick={() => void save()}>
                  Enregistrer (désactiver l'IA)
                </Button>
              </div>
            ) : (
              <div className="space-y-4">
                {external && (
                  <>
                    <Alert tone="warning" title={`Données transmises à ${info.label}`}>
                      {ai.disclosure || DISCLOSURE_DEFAULT} Cette autorisation est révocable à tout moment en revenant sur « Aucune IA ».
                    </Alert>
                    <div
                      className="flex items-start gap-3 rounded-xl px-3.5 py-3"
                      style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}
                    >
                      <div className="mt-0.5">
                        <Toggle checked={consent} onChange={setConsent} label="Consentement IA distante" />
                      </div>
                      <div className="text-[12px] leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                        <strong style={{ color: 'var(--text-primary)' }}>Consentement explicite requis.</strong> J'ai lu la notice ci-dessus et
                        j'accepte que mes messages soient transmis à {info.label}. Je sais que je peux désactiver ce fournisseur à tout moment.
                        Aucun fichier de mon PC n'est envoyé automatiquement.
                      </div>
                    </div>
                  </>
                )}

                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  <Field
                    label="Modèle"
                    hint={`Exemple par défaut : ${info.default_model}. Utilisez le nom exact du modèle disponible chez le fournisseur.`}
                  >
                    <input
                      className="input"
                      value={model}
                      onChange={(event) => setModel(event.target.value)}
                      placeholder={info.default_model}
                    />
                  </Field>
                  {provider === 'ollama' ? (
                    <Field label="Adresse d'Ollama" hint="Doit pointer vers votre machine locale (127.0.0.1 ou localhost).">
                      <input
                        className="input font-mono-code text-[12px]"
                        value={ollamaUrl}
                        onChange={(event) => setOllamaUrl(event.target.value)}
                        placeholder="http://127.0.0.1:11434"
                      />
                    </Field>
                  ) : (
                    <Field
                      label="Clé API"
                      hint={
                        effectiveHasKey
                          ? "Une clé est déjà enregistrée, chiffrée avec DPAPI (liée à votre compte Windows). Laissez vide pour la conserver."
                          : "La clé est chiffrée avec DPAPI et n'apparaît jamais dans les journaux, exports ou sauvegardes."
                      }
                    >
                      <div className="flex gap-2">
                        <div className="relative flex-1">
                          <input
                            className="input pr-10 font-mono-code text-[12px]"
                            type={showKey ? 'text' : 'password'}
                            value={apiKey}
                            onChange={(event) => setApiKey(event.target.value)}
                            placeholder={effectiveHasKey ? '•••••••••••• (clé enregistrée)' : 'Collez votre clé API ici'}
                            autoComplete="off"
                          />
                          <button
                            type="button"
                            onClick={() => setShowKey((value) => !value)}
                            title={showKey ? 'Masquer la clé' : 'Afficher la clé saisie'}
                            style={{ position: 'absolute', right: 8, top: '50%', transform: 'translateY(-50%)', background: 'none', border: 'none', color: 'var(--text-muted)', cursor: 'pointer', display: 'inline-flex' }}
                          >
                            {showKey ? <EyeOff size={15} /> : <Eye size={15} />}
                          </button>
                        </div>
                        {effectiveHasKey && (
                          <Button variant="danger" icon={Trash2} loading={clearing} onClick={() => void deleteKey()}>
                            Supprimer
                          </Button>
                        )}
                      </div>
                    </Field>
                  )}
                </div>

                {provider === 'ollama' && (
                  <Alert tone="info" title="Prérequis Ollama">
                    Installez Ollama et téléchargez un modèle (par exemple <span className="font-mono-code">llama3.2</span>) sur cette machine.
                    NEMESIS contacte uniquement <span className="font-mono-code">{ollamaUrl || 'http://127.0.0.1:11434'}</span> en local.
                  </Alert>
                )}

                <div className="flex flex-wrap items-center gap-2">
                  <Button variant="primary" icon={Save} loading={saving} disabled={!changed} onClick={() => void save()}>
                    Enregistrer la configuration
                  </Button>
                  <Button icon={Wifi} loading={probing} disabled={ai.provider === 'none'} onClick={() => void probe()}>
                    Tester la configuration enregistrée
                  </Button>
                  {!changed && <span className="hint">Aucune modification en attente.</span>}
                </div>

                {probeResult && (
                  <Alert tone={probeResult.ok ? 'success' : 'warning'} title={probeResult.ok ? 'Test réussi' : 'Test échoué'} icon={probeResult.ok ? CheckCircle2 : XCircle}>
                    {probeResult.message}
                    {probeResult.models && probeResult.models.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {probeResult.models.map((name) => (
                          <Badge key={name} tone="neutral">{name}</Badge>
                        ))}
                      </div>
                    )}
                  </Alert>
                )}
              </div>
            )}
          </Card>

          <Card>
            <CardTitle
              title="Mémoire locale des conversations"
              subtitle="Facultative. Si elle est activée, les messages sont stockés uniquement dans la base locale NEMESIS, jamais ailleurs."
              icon={BrainCircuit}
            />
            <SwitchRow
              title="Conserver l'historique des échanges avec l'IA"
              description="L'historique est utilisé pour donner du contexte au modèle. Vous pouvez l'effacer à tout moment."
              checked={memoryEnabled}
              onChange={setMemoryEnabled}
            />
            <div className="flex flex-wrap items-center gap-2 mt-2">
              {provider === 'ollama' || external ? (
                <Button
                  icon={Save}
                  loading={saving}
                  disabled={memoryEnabled === ai.memory_enabled && provider === ai.provider}
                  onClick={() => void save()}
                >
                  Appliquer la préférence de mémoire
                </Button>
              ) : null}
              <Button variant="ghost" icon={Eraser} disabled={!ai.memory_enabled && ai.history.length === 0} onClick={() => void clearMemory()}>
                Effacer la mémoire IA
              </Button>
              <span className="hint">{ai.history.length} message(s) mémorisé(s).</span>
            </div>
            {ai.history.length > 0 && (
              <div className="mt-4 space-y-2 max-h-64 overflow-y-auto pr-1">
                {ai.history.slice(-12).map((message) => (
                  <div key={message.id} className="rounded-xl px-3 py-2" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                    <div className="flex items-center justify-between gap-2 text-[11px]" style={{ color: 'var(--text-muted)' }}>
                      <span className="font-semibold uppercase tracking-wide">{message.role === 'user' ? 'Vous' : boot.config.assistant_name}</span>
                      <span>{formatDateTime(message.created_at)} · {message.provider}</span>
                    </div>
                    <div className="text-[12px] mt-1 whitespace-pre-wrap" style={{ color: 'var(--text-primary)' }}>{message.content}</div>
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
                <div className="text-[11px] uppercase tracking-wide" style={{ color: 'var(--text-muted)' }}>Fournisseur actif</div>
                <div className="text-[14px] font-semibold mt-0.5" style={{ color: 'var(--text-primary)' }}>{savedInfo.label}</div>
                <div className="text-[11.5px] mt-0.5" style={{ color: 'var(--text-secondary)' }}>
                  {ai.provider === 'none' ? 'Aucune donnée IA traitée.' : `Modèle : ${ai.model || 'non défini'}`}
                </div>
              </div>
              <div className="flex items-center justify-between text-[12.5px]">
                <span style={{ color: 'var(--text-secondary)' }}>Disponibilité</span>
                <Badge tone={ai.available ? 'success' : 'warning'}>{ai.available ? 'Prête' : 'Non prête'}</Badge>
              </div>
              <div className="flex items-center justify-between text-[12.5px]">
                <span style={{ color: 'var(--text-secondary)' }}>Consentement</span>
                <Badge tone={ai.consent_acknowledged || ai.provider === 'none' ? 'success' : 'warning'}>
                  {ai.provider === 'none' ? 'Sans objet' : ai.consent_acknowledged ? 'Donné' : 'Requis'}
                </Badge>
              </div>
              <div className="flex items-center justify-between text-[12.5px]">
                <span style={{ color: 'var(--text-secondary)' }}>Clé API chiffrée</span>
                <Badge tone={savedInfo.needs_key ? (ai.has_key ? 'success' : 'warning') : 'neutral'}>
                  {savedInfo.needs_key ? (ai.has_key ? 'Enregistrée (DPAPI)' : 'Absente') : 'Non requise'}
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
            </div>
            <div className="mt-4">
              <Button className="w-full" icon={ShieldCheck} onClick={() => navigate('permissions')}>
                Gérer les permissions réseau et IA
              </Button>
            </div>
          </Card>

          <Card>
            <CardTitle title="Protection de vos données" subtitle="Principes appliqués par NEMESIS." icon={KeyRound} />
            <ul className="space-y-3 text-[12.5px] leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
              <li className="flex gap-2.5">
                <ShieldCheck size={15} className="shrink-0 mt-0.5" style={{ color: 'var(--success)' }} />
                <span>Aucune clé API dans le code source : elles sont saisies par vous et chiffrées avec Windows DPAPI.</span>
              </li>
              <li className="flex gap-2.5">
                <ShieldCheck size={15} className="shrink-0 mt-0.5" style={{ color: 'var(--success)' }} />
                <span>Aucun fichier n'est envoyé automatiquement à un fournisseur d'IA. Seuls les textes que vous tapez dans l'assistant sont transmis, après confirmation.</span>
              </li>
              <li className="flex gap-2.5">
                <ShieldCheck size={15} className="shrink-0 mt-0.5" style={{ color: 'var(--success)' }} />
                <span>Ollama reste strictement local (127.0.0.1) et ne nécessite ni compte ni Internet.</span>
              </li>
              <li className="flex gap-2.5">
                <ShieldCheck size={15} className="shrink-0 mt-0.5" style={{ color: 'var(--success)' }} />
                <span>Les fournisseurs distants exigent les permissions « Services IA externes » et « Accès réseau », refusées par défaut.</span>
              </li>
            </ul>
          </Card>

          {ai.history.length === 0 && (
            <Card>
              <EmptyState
                icon={Sparkles}
                title="Générer des règles avec l'IA"
                description="Une fois un fournisseur configuré, décrivez une règle en français dans le Créateur de workflows : l'IA prépare un brouillon que vous validez."
                action={<Button size="sm" icon={Sparkles} onClick={() => navigate('workflows')}>Ouvrir le créateur</Button>}
              />
            </Card>
          )}
        </div>
      </div>
    </div>
  )
}
