import { useMemo, useState } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  Bot,
  BrainCircuit,
  Check,
  CheckCircle2,
  FolderOpen,
  FolderPlus,
  Moon,
  Rocket,
  ShieldCheck,
  Sparkles,
  Sun,
  UserRound,
  Wand2,
  X,
} from 'lucide-react'
import logo from '../assets/logo.png'
import { call } from '../lib/bridge'
import { errMessage, useApp } from '../lib/app-context'
import { usePickFolder } from '../lib/actions'
import type { ThemeMode } from '../types'
import { Alert, Badge, Button, Field, Toggle } from './ui'
import { cn } from '../lib/cn'

const STEPS = [
  { id: 'welcome', title: 'Bienvenue', icon: Rocket },
  { id: 'folders', title: 'Dossiers', icon: FolderOpen },
  { id: 'organize', title: 'Organisation', icon: Wand2 },
  { id: 'ai', title: 'IA facultative', icon: BrainCircuit },
  { id: 'finish', title: 'Apparence & résumé', icon: UserRound },
]

const AI_REASON_LABELS: Record<string, string> = {
  no_provider: "Aucun fournisseur IA n'est activé sur cet ordinateur.",
  disabled: 'Le service IA est temporairement désactivé.',
  permission_denied: 'Les permissions « Services IA externes » et « Accès réseau » ne sont pas accordées.',
  offline: 'Aucune connexion Internet : le fournisseur IA distant est indisponible.',
  quota_exceeded: "La limite quotidienne d'utilisation de l'IA est atteinte.",
}

export function Onboarding() {
  const { boot, refresh, notify } = useApp()
  const pickFolder = usePickFolder()
  const cfg = boot.config
  const ai = boot.ai

  const [step, setStep] = useState(0)
  const [folders, setFolders] = useState<string[]>(cfg.watched_folders || [])
  const [picking, setPicking] = useState(false)
  const [autoOrganize, setAutoOrganize] = useState(Boolean(cfg.auto_organize))
  const [events, setEvents] = useState<string[]>(cfg.watcher_events?.length ? cfg.watcher_events : ['created', 'moved'])
  const [consent, setConsent] = useState(Boolean(ai.consent_acknowledged))
  const [memory, setMemory] = useState(Boolean(ai.memory_enabled))
  const [name, setName] = useState(cfg.assistant_name || 'NEMESIS')
  const [theme, setThemeLocal] = useState<ThemeMode>(cfg.theme || 'dark')
  const [autostart, setAutostart] = useState(Boolean(boot.autostart_enabled))
  const [submitting, setSubmitting] = useState(false)
  const [skipping, setSkipping] = useState(false)

  const configured = Boolean(ai.provider) && ai.provider !== 'none'
  const isExternal = configured && Boolean(ai.external)
  const StepIcon = STEPS[step].icon

  const progress = useMemo(() => Math.round(((step + 1) / STEPS.length) * 100), [step])

  const pickTheme = (mode: ThemeMode) => {
    setThemeLocal(mode)
    document.documentElement.classList.toggle('dark', mode === 'dark')
    document.documentElement.style.colorScheme = mode
  }

  const addFolder = async () => {
    setPicking(true)
    try {
      const folder = await pickFolder()
      if (!folder) return
      if (folders.includes(folder)) {
        notify('info', 'Ce dossier est déjà dans la liste.')
        return
      }
      setFolders((prev) => [...prev, folder])
    } finally {
      setPicking(false)
    }
  }

  const toggleEvent = (event: string) => {
    setEvents((prev) => (prev.includes(event) ? prev.filter((e) => e !== event) : [...prev, event]))
  }

  const validateStep = (): boolean => {
    if (step === 1) {
      if (folders.length === 0) {
        notify('warning', 'Ajoutez au moins un dossier à surveiller pour continuer.')
        return false
      }
    }
    if (step === 4) {
      if (!name.trim()) {
        notify('warning', "Donnez un nom à votre assistant (1 à 40 caractères).")
        return false
      }
    }
    return true
  }

  const next = () => {
    if (!validateStep()) return
    setStep((value) => Math.min(STEPS.length - 1, value + 1))
  }

  const back = () => setStep((value) => Math.max(0, value - 1))

  const skip = async () => {
    setSkipping(true)
    try {
      await call('skip_onboarding')
      notify('info', 'Assistant passé : NEMESIS démarre en mode local avec les réglages par défaut.')
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setSkipping(false)
    }
  }

  const finish = async () => {
    if (!validateStep()) return
    setSubmitting(true)
    try {
      const payload: Record<string, unknown> = {
        assistant_name: name.trim() || 'NEMESIS',
        theme,
        watched_folders: folders,
        watched_events: events.length ? events : ['created', 'moved'],
        auto_organize: autoOrganize,
        autostart,
        ai_memory: configured ? memory : false,
      }
      if (configured) {
        payload.ai_consent = isExternal ? consent : true
      }
      await call('complete_onboarding', payload)
      if (theme !== cfg.theme) {
        document.documentElement.classList.toggle('dark', theme === 'dark')
      }
      notify('success', 'Configuration terminée. Bienvenue dans NEMESIS !')
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setSubmitting(false)
    }
  }

  const eventOptions = [
    { id: 'created', label: 'Fichier créé', hint: 'Nouveau fichier déposé ou copié' },
    { id: 'moved', label: 'Fichier déplacé', hint: 'Fichier déplacé dans le dossier' },
    { id: 'modified', label: 'Fichier modifié', hint: 'Contenu modifié (plus bruyant)' },
  ]

  const aiSummary = !configured
    ? 'Aucune IA active (mode local)'
    : `${ai.provider_label}${isExternal ? ' · fournisseur distant' : ' · modèle local'}`

  const aiReason = ai.reason ? AI_REASON_LABELS[ai.reason] || ai.message : ai.message

  return (
    <div
      className="fixed inset-0 z-[85] overflow-y-auto"
      style={{
        background:
          'radial-gradient(900px 500px at 12% -10%, color-mix(in srgb, var(--accent) 26%, transparent), transparent 60%), radial-gradient(700px 420px at 100% 0%, color-mix(in srgb, var(--accent-blue) 20%, transparent), transparent 55%), var(--bg-app)',
      }}
    >
      <div className="mx-auto max-w-5xl px-4 py-6 md:py-10">
        {/* En-tête */}
        <div className="flex items-center justify-between gap-3 mb-5">
          <div className="flex items-center gap-3">
            <div
              className="flex h-11 w-11 items-center justify-center rounded-2xl overflow-hidden"
              style={{ background: 'var(--gradient-brand)', boxShadow: 'var(--shadow-glow)' }}
            >
              <img src={logo} alt="" className="h-10 w-10 object-contain" />
            </div>
            <div>
              <div className="text-[16px] font-bold leading-tight" style={{ color: 'var(--text-primary)' }}>
                Configuration de NEMESIS
              </div>
              <div className="text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
                {STEPS.length} étapes rapides · tout reste sur ce PC
              </div>
            </div>
          </div>
          <Button variant="ghost" icon={X} loading={skipping} onClick={() => void skip()}>
            Passer (mode local par défaut)
          </Button>
        </div>

        {/* Étapes */}
        <div className="flex items-center gap-1.5 md:gap-2 mb-5 overflow-x-auto pb-1">
          {STEPS.map((item, index) => {
            const Icon = item.icon
            const done = index < step
            const current = index === step
            return (
              <button
                key={item.id}
                type="button"
                disabled={index > step}
                onClick={() => { if (index < step) setStep(index) }}
                className="flex items-center gap-2 rounded-xl px-2.5 md:px-3 py-2 text-[11.5px] md:text-[12px] font-semibold shrink-0 transition-all"
                style={{
                  background: current ? 'var(--accent-soft)' : 'var(--bg-surface)',
                  border: `1px solid ${current ? 'color-mix(in srgb, var(--accent) 40%, transparent)' : 'var(--border-subtle)'}`,
                  color: current ? 'var(--accent)' : done ? 'var(--text-primary)' : 'var(--text-muted)',
                  cursor: index < step ? 'pointer' : 'default',
                  opacity: index > step ? 0.65 : 1,
                }}
              >
                {done ? <Check size={14} style={{ color: 'var(--success)' }} /> : <Icon size={14} />}
                <span className="hidden sm:inline">{item.title}</span>
                <span className="sm:hidden">{index + 1}</span>
              </button>
            )
          })}
        </div>
        <div className="progress-track mb-5" style={{ height: 5 }}>
          <div className="progress-fill" style={{ width: `${progress}%` }} />
        </div>

        <div className="card p-5 md:p-7">
          <div className="flex items-start gap-3 mb-5">
            <span
              className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl"
              style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}
            >
              <StepIcon size={21} />
            </span>
            <div>
              <h2 className="text-lg md:text-xl font-bold" style={{ color: 'var(--text-primary)' }}>
                {step === 0 && `Bienvenue, je suis ${cfg.assistant_name || 'NEMESIS'}`}
                {step === 1 && 'Quels dossiers surveiller ?'}
                {step === 2 && 'Comment organiser vos fichiers ?'}
                {step === 3 && "L'intelligence artificielle sur cet ordinateur"}
                {step === 4 && 'Derniers réglages & résumé'}
              </h2>
              <p className="text-[12.5px] mt-1 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                {step === 0 && "Un assistant Windows local-first : vos fichiers, règles et données restent sur votre ordinateur."}
                {step === 1 && "NEMESIS ne lit et ne range que les dossiers que vous choisissez. Vous pourrez en ajouter ou en retirer à tout moment."}
                {step === 2 && "Choisissez le comportement par défaut. Les déplacements et renommages demandent votre confirmation sauf si vous en décidez autrement."}
                {step === 3 && "L'IA est configurée par le propriétaire de l'installation dans l’espace admin. Vous en profitez pleinement sans jamais saisir de clé ni de paramètre technique."}
                {step === 4 && "Personnalisez l'apparence, puis vérifiez votre configuration avant d'être prêt."}
              </p>
            </div>
          </div>

          {/* Étape 0 — Bienvenue */}
          {step === 0 && (
            <div className="space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                {[
                  {
                    icon: ShieldCheck,
                    title: '100 % local par défaut',
                    text: 'Aucun compte, aucun serveur central. La base de données, les journaux et les règles restent dans votre dossier local NEMESIS.',
                    tone: 'var(--success)',
                  },
                  {
                    icon: FolderOpen,
                    title: 'Tri réversible',
                    text: 'Classement par catégorie, nettoyage des noms, doublons SHA-256, rapports PDF/Excel. Chaque opération est annulable.',
                    tone: 'var(--accent)',
                  },
                  {
                    icon: Sparkles,
                    title: 'Services facultatifs',
                    text: "L'IA et le Hub Cloud ne s'activent que sur autorisation explicite. NEMESIS demande seulement à GitHub s'il existe une nouvelle version ; tu peux couper cette vérification dans les Réglages.",
                    tone: 'var(--info)',
                  },
                ].map((card) => {
                  const Icon = card.icon
                  return (
                    <div key={card.title} className="rounded-2xl p-4" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                      <span className="flex h-9 w-9 items-center justify-center rounded-xl mb-2.5" style={{ background: 'var(--bg-surface)', color: card.tone }}>
                        <Icon size={18} />
                      </span>
                      <div className="text-[13px] font-semibold" style={{ color: 'var(--text-primary)' }}>{card.title}</div>
                      <div className="text-[12px] mt-1 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>{card.text}</div>
                    </div>
                  )
                })}
              </div>
              <Alert tone="info" title="Vous gardez toujours le contrôle">
                Vous pouvez ignorer cet assistant (« Passer ») : NEMESIS démarrera immédiatement en mode local avec les réglages par défaut.
                Chaque choix reste modifiable dans les pages Permissions, Paramètres, IA et Services.
              </Alert>
            </div>
          )}

          {/* Étape 1 — Dossiers */}
          {step === 1 && (
            <div className="space-y-4">
              <div className="flex flex-wrap gap-2">
                <Button variant="primary" icon={FolderPlus} loading={picking} onClick={() => void addFolder()}>
                  Ajouter un dossier…
                </Button>
                <span className="hint self-center">Sélectionnez vos dossiers de téléchargement, documents ou bureau.</span>
              </div>
              {folders.length === 0 ? (
                <div
                  className="rounded-2xl p-8 text-center"
                  style={{ background: 'var(--bg-elevated)', border: '1px dashed var(--border-strong)' }}
                >
                  <FolderOpen size={26} className="mx-auto mb-2" style={{ color: 'var(--text-muted)' }} />
                  <div className="text-[13px] font-semibold" style={{ color: 'var(--text-primary)' }}>
                    Aucun dossier surveillé pour l'instant
                  </div>
                  <div className="text-[12px] mt-1" style={{ color: 'var(--text-secondary)' }}>
                    Ajoutez au moins un dossier pour que NEMESIS puisse analyser et classer vos fichiers.
                  </div>
                </div>
              ) : (
                <div className="space-y-2">
                  {folders.map((folder) => (
                    <div
                      key={folder}
                      className="flex items-center gap-3 rounded-xl px-3.5 py-3"
                      style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}
                    >
                      <FolderOpen size={17} className="shrink-0" style={{ color: 'var(--accent)' }} />
                      <span className="font-mono-code text-[12px] flex-1 min-w-0 break-all" style={{ color: 'var(--text-primary)' }}>
                        {folder}
                      </span>
                      <button
                        type="button"
                        className="btn btn-ghost btn-icon"
                        title="Retirer ce dossier"
                        aria-label="Retirer ce dossier"
                        onClick={() => setFolders((prev) => prev.filter((f) => f !== folder))}
                      >
                        <X size={15} />
                      </button>
                    </div>
                  ))}
                </div>
              )}
              <Alert tone="success" title="Sécurité des chemins">
                NEMESIS refuse toute opération hors des dossiers surveillés et des périmètres que vous ajoutez explicitement dans Permissions.
                La suppression définitive de fichiers et l'exécution de programmes sont désactivées.
              </Alert>
            </div>
          )}

          {/* Étape 2 — Organisation */}
          {step === 2 && (
            <div className="space-y-4">
              <div className="rounded-2xl px-4" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                <div className="flex items-center justify-between gap-4 py-3.5">
                  <div className="min-w-0">
                    <div className="text-[13.5px] font-semibold" style={{ color: 'var(--text-primary)' }}>
                      Organiser automatiquement les nouveaux fichiers
                    </div>
                    <div className="text-[12px] mt-0.5 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                      Chaque nouveau fichier détecté déclenche un classement du dossier concerné. Désactivé par défaut : vous pouvez lancer
                      les classements manuellement depuis Gestion des fichiers. Les déplacements restent soumis à vos permissions.
                    </div>
                  </div>
                  <Toggle checked={autoOrganize} onChange={setAutoOrganize} label="Organisation automatique" />
                </div>
              </div>

              <div>
                <label className="label">Événements déclenchant la surveillance</label>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                  {eventOptions.map((option) => {
                    const active = events.includes(option.id)
                    return (
                      <button
                        key={option.id}
                        type="button"
                        onClick={() => toggleEvent(option.id)}
                        className="text-left rounded-xl px-3.5 py-3"
                        style={{
                          background: active ? 'var(--accent-soft)' : 'var(--bg-elevated)',
                          border: `1px solid ${active ? 'color-mix(in srgb, var(--accent) 42%, transparent)' : 'var(--border-subtle)'}`,
                          cursor: 'pointer',
                        }}
                      >
                        <div className="flex items-center gap-2">
                          <span
                            className="flex h-4 w-4 items-center justify-center rounded"
                            style={{
                              background: active ? 'var(--gradient-brand)' : 'var(--bg-surface)',
                              border: '1px solid var(--border-strong)',
                              color: '#fff',
                            }}
                          >
                            {active && <Check size={11} />}
                          </span>
                          <span className="text-[12.5px] font-semibold" style={{ color: 'var(--text-primary)' }}>{option.label}</span>
                        </div>
                        <div className="text-[11px] mt-1" style={{ color: 'var(--text-secondary)' }}>{option.hint}</div>
                      </button>
                    )
                  })}
                </div>
              </div>

              <Alert tone="info" title="Permissions par défaut">
                Lecture, surveillance et organisation sont autorisées. Les <strong>déplacements</strong> et <strong>renommages</strong> demandent
                votre confirmation. L'accès réseau, l'IA externe, la suppression et l'exécution de programmes sont refusés.
              </Alert>
            </div>
          )}

          {/* Étape 3 — IA */}
          {step === 3 && (
            <div className="space-y-4">
              <div className="rounded-2xl p-4" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                <div className="flex items-start gap-3">
                  <span
                    className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl"
                    style={{
                      background: configured ? 'var(--gradient-brand)' : 'var(--bg-surface)',
                      color: configured ? '#fff' : 'var(--text-secondary)',
                    }}
                  >
                    {configured ? <Sparkles size={18} /> : <Bot size={18} />}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-[13.5px] font-semibold" style={{ color: 'var(--text-primary)' }}>
                        {configured ? ai.provider_label : 'Aucune IA active (mode local)'}
                      </span>
                      {configured && (
                        <Badge tone={isExternal ? 'warning' : 'success'}>
                          {isExternal ? 'Fournisseur distant' : 'Modèle local'}
                        </Badge>
                      )}
                      {configured && (
                        <Badge tone={ai.available ? 'success' : 'warning'}>
                          {ai.available ? 'Disponible' : 'Indisponible'}
                        </Badge>
                      )}
                    </div>
                    <div className="text-[12px] mt-1 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                      {configured
                        ? ai.available
                          ? isExternal
                            ? 'Prête à être utilisée après votre consentement explicite pour chaque envoi.'
                            : 'Le modèle fonctionne localement : aucune donnée ne quitte ce PC.'
                          : aiReason
                        : "Le propriétaire de l'installation peut activer un modèle local ou un fournisseur distant dans l’espace admin. Sans IA, tout NEMESIS reste entièrement fonctionnel."}
                    </div>
                  </div>
                </div>
              </div>

              {!configured && (
                <Alert tone="success" title="Sans IA : un choix complet">
                  Le tri, la surveillance, les règles, les rapports PDF/Excel, les notifications et l'historique fonctionnent sans IA.
                  Vous pourrez en profiter plus tard si le propriétaire active un fournisseur.
                </Alert>
              )}

              {configured && !ai.available && (
                <Alert tone="warning" title="IA indisponible pour le moment">
                  {aiReason}
                </Alert>
              )}

              {isExternal && (
                <>
                  <Alert tone="warning" title={`Données transmises à ${ai.provider_label}`}>
                    {ai.disclosure ||
                      "En utilisant l'IA, le texte de vos messages est transmis au fournisseur choisi. NEMESIS n'envoie jamais vos fichiers automatiquement."}
                  </Alert>
                  <div className="rounded-2xl p-4" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                    <label className="flex items-start gap-2.5 cursor-pointer text-[12px] leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                      <input type="checkbox" className="mt-1" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
                      <span>
                        J'ai lu la notice et j'accepte que mes messages soient transmis à{' '}
                        <strong style={{ color: 'var(--text-primary)' }}>{ai.provider_label}</strong>. Aucun fichier n'est envoyé automatiquement.
                        Je peux retirer ce consentement à tout moment dans la page Intelligence artificielle.
                      </span>
                    </label>
                  </div>
                </>
              )}

              {configured && !isExternal && ai.available && (
                <Alert tone="success" title="Traitement local">
                  Le modèle d'intelligence artificielle fonctionne sur votre ordinateur : aucune donnée ne quitte la machine.
                </Alert>
              )}

              {configured && (
                <div className="flex items-center justify-between gap-4 rounded-2xl px-4 py-3" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                  <div>
                    <div className="text-[12.5px] font-semibold" style={{ color: 'var(--text-primary)' }}>Mémoriser les conversations (facultatif)</div>
                    <div className="text-[11.5px] mt-0.5" style={{ color: 'var(--text-secondary)' }}>
                      Stockées uniquement dans la base locale NEMESIS de votre profil. Effaçables à tout moment.
                    </div>
                  </div>
                  <Toggle checked={memory} onChange={setMemory} label="Mémoire locale" />
                </div>
              )}
            </div>
          )}

          {/* Étape 4 — Apparence & résumé */}
          {step === 4 && (
            <div className="space-y-5">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <Field label="Nom de votre assistant" hint="1 à 40 caractères, affiché dans l'interface.">
                  <input
                    className="input"
                    value={name}
                    maxLength={40}
                    onChange={(event) => setName(event.target.value)}
                    placeholder="NEMESIS"
                  />
                </Field>
                <div>
                  <label className="label">Thème de l'interface</label>
                  <div className="grid grid-cols-2 gap-2.5">
                    {(
                      [
                        ['dark', 'Sombre', Moon],
                        ['light', 'Clair', Sun],
                      ] as Array<[ThemeMode, string, typeof Moon]>
                    ).map(([mode, label, Icon]) => (
                      <button
                        key={mode}
                        type="button"
                        onClick={() => pickTheme(mode)}
                        className="flex items-center gap-2 rounded-xl px-3.5 py-2.5 text-[12.5px] font-semibold"
                        style={{
                          background: theme === mode ? 'var(--accent-soft)' : 'var(--bg-elevated)',
                          border: `1px solid ${theme === mode ? 'color-mix(in srgb, var(--accent) 42%, transparent)' : 'var(--border-subtle)'}`,
                          color: theme === mode ? 'var(--accent)' : 'var(--text-secondary)',
                          cursor: 'pointer',
                        }}
                      >
                        <Icon size={16} />
                        {label}
                        {theme === mode && <Check size={14} className="ml-auto" />}
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              <div className="rounded-2xl px-4" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                <div className="flex items-center justify-between gap-4 py-3.5">
                  <div>
                    <div className="text-[13px] font-semibold" style={{ color: 'var(--text-primary)' }}>Lancer NEMESIS au démarrage de Windows</div>
                    <div className="text-[11.5px] mt-0.5" style={{ color: 'var(--text-secondary)' }}>
                      Facultatif. Démarre NEMESIS à l'ouverture de votre session Windows (sans droits administrateur) ; désactivable à tout moment.
                    </div>
                  </div>
                  <Toggle checked={autostart} onChange={setAutostart} label="Démarrage automatique" />
                </div>
              </div>

              <div className="rounded-2xl p-4" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                <div className="text-[12px] font-bold uppercase tracking-wide mb-3" style={{ color: 'var(--text-muted)' }}>
                  Résumé de votre configuration
                </div>
                <div className="space-y-2 text-[12.5px]">
                  {[
                    ["Nom de l'assistant", name.trim() || 'NEMESIS'],
                    ['Thème', theme === 'dark' ? 'Sombre' : 'Clair'],
                    ['Dossiers surveillés', folders.length ? folders.join(' · ') : 'Aucun'],
                    ['Organisation automatique', autoOrganize ? 'Activée (selon permissions)' : 'Désactivée (manuelle)'],
                    ['Événements surveillés', events.length ? events.join(', ') : 'created, moved (par défaut)'],
                    ['Intelligence artificielle', aiSummary],
                    ['Mémoire IA locale', configured ? (memory ? 'Activée' : 'Désactivée') : 'Sans objet'],
                    ['Démarrage Windows', autostart ? 'Activé' : 'Désactivé'],
                  ].map(([label, value]) => (
                    <div key={label} className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-0.5 sm:gap-4">
                      <span className="shrink-0" style={{ color: 'var(--text-secondary)' }}>{label}</span>
                      <span className="font-medium sm:text-right break-words" style={{ color: 'var(--text-primary)' }}>{value}</span>
                    </div>
                  ))}
                </div>
              </div>

              {isExternal && (
                <Alert tone="warning" title="Rappel : permissions requises pour l'IA distante">
                  « Services IA externes » et « Accès réseau » restent refusés par défaut. Autorisez-les dans la page Permissions quand
                  vous voudrez discuter avec l'IA distante. En attendant, tout le reste fonctionne localement.
                </Alert>
              )}
            </div>
          )}

          {/* Navigation */}
          <div
            className="flex flex-wrap items-center justify-between gap-2 mt-6 pt-4"
            style={{ borderTop: '1px solid var(--border-subtle)' }}
          >
            <Button variant="ghost" icon={ArrowLeft} onClick={back} disabled={step === 0 || submitting}>
              Précédent
            </Button>
            <div className="flex items-center gap-2">
              <span className="text-[11.5px] hidden sm:inline" style={{ color: 'var(--text-muted)' }}>
                Étape {step + 1} sur {STEPS.length}
              </span>
              {step < STEPS.length - 1 ? (
                <Button variant="primary" icon={ArrowRight} onClick={next}>
                  Continuer
                </Button>
              ) : (
                <Button variant="primary" icon={CheckCircle2} loading={submitting} onClick={() => void finish()}>
                  Terminer et ouvrir NEMESIS
                </Button>
              )}
            </div>
          </div>
        </div>

        <div className={cn('mt-4 text-center text-[11px]')} style={{ color: 'var(--text-muted)' }}>
          {boot.app.name} v{boot.app.version} · Licence AGPL-3.0-or-later · Vos données restent dans{' '}
          <span className="font-mono-code">{boot.app.data_dir}</span>
        </div>
      </div>
    </div>
  )
}
