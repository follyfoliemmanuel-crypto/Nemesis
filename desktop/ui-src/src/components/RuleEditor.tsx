import { useMemo, useState } from 'react'
import { ChevronDown, Save, Sparkles, Wand2 } from 'lucide-react'
import { call } from '../lib/bridge'
import { errMessage, useApp } from '../lib/app-context'
import { formatBytes, scheduleText } from '../lib/format'
import type { Rule, RuleDraft } from '../types'
import { Alert, Badge, Button, CodeBlock, Field, Toggle } from './ui'

interface RuleEditorProps {
  initial?: Partial<Rule>
  folders: string[]
  onSubmit: (draft: RuleDraft) => Promise<boolean>
  onCancel?: () => void
  submitLabel?: string
}

const ACTION_OPTIONS = [
  { value: 'organize', label: 'Classer / organiser le fichier' },
  { value: 'move', label: 'Déplacer vers un dossier' },
  { value: 'rename', label: 'Renommer le fichier' },
  { value: 'process_pdf', label: 'Analyser un PDF' },
  { value: 'process_excel', label: 'Analyser un classeur Excel' },
  { value: 'scan_folder', label: 'Scanner un dossier' },
  { value: 'notify', label: 'Notification NEMESIS' },
  { value: 'undo_last', label: 'Annuler le dernier lot' },
]

function localTimezone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
  } catch {
    return 'UTC'
  }
}

export function RuleEditor({ initial, folders, onSubmit, onCancel, submitLabel = 'Enregistrer la règle' }: RuleEditorProps) {
  const { boot, notify } = useApp()
  const ai = boot.ai
  const init = initial || {}
  const initTrigger = (init.trigger || {}) as Record<string, unknown>
  const initConditions = (init.conditions || {}) as Record<string, unknown>
  const initAction = (init.action || {}) as Record<string, unknown>
  const initScope = (init.scope || {}) as { folders?: string[] }

  const [name, setName] = useState(String(init.name ?? ''))
  const [description, setDescription] = useState(String(init.description ?? ''))
  const [enabled, setEnabled] = useState(init.enabled !== false)
  const [triggerType, setTriggerType] = useState<string>(String(init.trigger_type ?? 'folder.watch'))
  const [events, setEvents] = useState<string[]>(
    Array.isArray(initTrigger.events) ? (initTrigger.events as string[]) : ['created', 'moved']
  )
  const [cron, setCron] = useState(String(initTrigger.cron ?? '0 9 * * 1-5'))
  const [timezone, setTimezone] = useState(String(initTrigger.timezone ?? localTimezone()))

  const initExt = Array.isArray(initConditions.extensions) ? (initConditions.extensions as string[]).join(', ') : ''
  const [extensions, setExtensions] = useState(initExt)
  const [nameContains, setNameContains] = useState(String(initConditions.name_contains ?? ''))
  const [nameRegex, setNameRegex] = useState(String(initConditions.name_regex ?? ''))
  const [minSizeMb, setMinSizeMb] = useState(
    initConditions.min_size_bytes ? String(Math.round((Number(initConditions.min_size_bytes) / 1048576) * 100) / 100) : ''
  )
  const [maxSizeMb, setMaxSizeMb] = useState(
    initConditions.max_size_bytes ? String(Math.round((Number(initConditions.max_size_bytes) / 1048576) * 100) / 100) : ''
  )
  const [olderThan, setOlderThan] = useState(String(initConditions.older_than_minutes ?? ''))
  const [sourceFolder, setSourceFolder] = useState(String(initConditions.source_folder ?? ''))
  const [onlyDuplicates, setOnlyDuplicates] = useState(Boolean(initConditions.only_duplicates))

  const [actionType, setActionType] = useState(String(init.action_type ?? 'organize'))
  const [cleanNames, setCleanNames] = useState(initAction.clean_names !== false)
  const [detectDuplicates, setDetectDuplicates] = useState(initAction.detect_duplicates !== false)
  const [isolateDuplicates, setIsolateDuplicates] = useState(initAction.isolate_duplicates !== false)
  const [destinationFolder, setDestinationFolder] = useState(String(initAction.destination_folder ?? ''))
  const [newName, setNewName] = useState(String(initAction.new_name ?? ''))
  const [pattern, setPattern] = useState(String(initAction.pattern ?? ''))
  const [maxPages, setMaxPages] = useState(String(initAction.max_pages ?? '10'))
  const [sampleRows, setSampleRows] = useState(String(initAction.sample_rows ?? '5'))
  const [message, setMessage] = useState(String(initAction.message ?? ''))
  const [scanFolder, setScanFolder] = useState(String(initAction.folder ?? ''))

  const [scopeFolders, setScopeFolders] = useState<string[]>(
    Array.isArray(initScope.folders) ? (initScope.folders as string[]) : []
  )
  const [policy, setPolicy] = useState<string>(String(init.policy ?? 'inherit'))

  const [submitting, setSubmitting] = useState(false)
  const [showAdvanced, setShowAdvanced] = useState(false)

  // IA
  const [aiPrompt, setAiPrompt] = useState('')
  const [aiConsent, setAiConsent] = useState(false)
  const [generating, setGenerating] = useState(false)
  const aiUsable = Boolean(ai.provider && ai.provider !== 'none') && ai.available

  const toggleEvent = (event: string) => {
    setEvents((prev) => (prev.includes(event) ? prev.filter((e) => e !== event) : [...prev, event]))
  }

  const toggleScope = (folder: string) => {
    setScopeFolders((prev) => (prev.includes(folder) ? prev.filter((f) => f !== folder) : [...prev, folder]))
  }

  const buildDraft = (): RuleDraft => {
    const trigger: Record<string, unknown> =
      triggerType === 'folder.watch'
        ? { events: events.length ? events : ['created', 'moved'] }
        : triggerType === 'schedule.cron'
          ? { cron: cron.trim(), timezone: timezone.trim() || 'UTC' }
          : {}
    const conditions: Record<string, unknown> = {}
    const extList = extensions
      .split(/[,;\s]+/)
      .map((e) => e.trim().toLowerCase())
      .filter(Boolean)
    if (extList.length) conditions.extensions = extList
    if (nameContains.trim()) conditions.name_contains = nameContains.trim()
    if (nameRegex.trim()) conditions.name_regex = nameRegex.trim()
    if (minSizeMb.trim() !== '') conditions.min_size_bytes = Math.round(Number(minSizeMb) * 1048576)
    if (maxSizeMb.trim() !== '') conditions.max_size_bytes = Math.round(Number(maxSizeMb) * 1048576)
    if (olderThan.trim() !== '') conditions.older_than_minutes = Number(olderThan)
    if (sourceFolder) conditions.source_folder = sourceFolder
    if (onlyDuplicates) conditions.only_duplicates = true

    let action: Record<string, unknown> = {}
    if (actionType === 'organize') {
      action = {
        clean_names: cleanNames,
        detect_duplicates: detectDuplicates,
        isolate_duplicates: isolateDuplicates,
      }
      if (destinationFolder.trim()) action.destination_folder = destinationFolder.trim()
    } else if (actionType === 'move') {
      action = { destination_folder: destinationFolder.trim() }
    } else if (actionType === 'rename') {
      action = { clean_names: pattern.trim() || newName.trim() ? false : cleanNames }
      if (newName.trim()) action.new_name = newName.trim()
      if (pattern.trim()) action.pattern = pattern.trim()
    } else if (actionType === 'process_pdf') {
      action = { max_pages: Number(maxPages) || 10 }
    } else if (actionType === 'process_excel') {
      action = { sample_rows: Number(sampleRows) || 5 }
    } else if (actionType === 'scan_folder') {
      action = scanFolder ? { folder: scanFolder } : {}
    } else if (actionType === 'notify') {
      action = { message: message.trim() }
    } else if (actionType === 'undo_last') {
      action = {}
    }

    return {
      name: name.trim(),
      description: description.trim(),
      trigger_type: triggerType as RuleDraft['trigger_type'],
      trigger,
      conditions,
      action_type: actionType,
      action,
      scope: { folders: scopeFolders },
      policy: policy as RuleDraft['policy'],
      enabled,
    }
  }

  const draft = useMemo(
    () => buildDraft(),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [name, description, triggerType, events, cron, timezone, extensions, nameContains, nameRegex, minSizeMb, maxSizeMb,
      olderThan, sourceFolder, onlyDuplicates, actionType, cleanNames, detectDuplicates, isolateDuplicates,
      destinationFolder, newName, pattern, maxPages, sampleRows, message, scanFolder, scopeFolders, policy, enabled]
  )

  const applyDraft = (raw: Record<string, unknown>) => {
    const t = (raw.trigger || {}) as Record<string, unknown>
    const c = (raw.conditions || {}) as Record<string, unknown>
    const a = (raw.action || {}) as Record<string, unknown>
    const s = (raw.scope || {}) as { folders?: string[] }
    if (raw.name) setName(String(raw.name))
    if (raw.description !== undefined) setDescription(String(raw.description))
    if (raw.trigger_type) setTriggerType(String(raw.trigger_type))
    if (Array.isArray(t.events)) setEvents(t.events.map(String))
    if (t.cron) setCron(String(t.cron))
    if (t.timezone) setTimezone(String(t.timezone))
    if (Array.isArray(c.extensions)) setExtensions(c.extensions.join(', '))
    setNameContains(c.name_contains ? String(c.name_contains) : '')
    setNameRegex(c.name_regex ? String(c.name_regex) : '')
    setMinSizeMb(c.min_size_bytes ? String(Math.round((Number(c.min_size_bytes) / 1048576) * 100) / 100) : '')
    setMaxSizeMb(c.max_size_bytes ? String(Math.round((Number(c.max_size_bytes) / 1048576) * 100) / 100) : '')
    setOlderThan(c.older_than_minutes ? String(c.older_than_minutes) : '')
    setSourceFolder(c.source_folder ? String(c.source_folder) : '')
    setOnlyDuplicates(Boolean(c.only_duplicates))
    if (raw.action_type) setActionType(String(raw.action_type))
    setCleanNames(a.clean_names !== false)
    setDetectDuplicates(a.detect_duplicates !== false)
    setIsolateDuplicates(a.isolate_duplicates !== false)
    setDestinationFolder(a.destination_folder ? String(a.destination_folder) : '')
    setNewName(a.new_name ? String(a.new_name) : '')
    setPattern(a.pattern ? String(a.pattern) : '')
    setMaxPages(a.max_pages ? String(a.max_pages) : '10')
    setSampleRows(a.sample_rows ? String(a.sample_rows) : '5')
    setMessage(a.message ? String(a.message) : '')
    setScanFolder(a.folder ? String(a.folder) : '')
    if (Array.isArray(s.folders)) setScopeFolders(s.folders.map(String))
    if (raw.policy) setPolicy(String(raw.policy))
    if (typeof raw.enabled === 'boolean') setEnabled(raw.enabled)
  }

  const generateWithAI = async () => {
    const prompt = aiPrompt.trim()
    if (!prompt) {
      notify('warning', 'Décris la règle souhaitée en quelques mots.')
      return
    }
    if (ai.external && !ai.consent_acknowledged) {
      notify('warning', "Accepte d'abord la notice de transmission dans la page Intelligence artificielle ou l'assistant.")
      return
    }
    if (ai.external && !aiConsent) {
      notify('warning', "Confirme l'envoi de cette description au fournisseur IA distant.")
      return
    }
    setGenerating(true)
    try {
      const res = await call<{ provider: string; draft: Record<string, unknown>; raw: Record<string, unknown> | null; valid: boolean; error: string | null }>(
        'ai_generate_rule',
        prompt,
        ai.external ? aiConsent : true
      )
      applyDraft(res.draft || res.raw || {})
      if (res.valid) {
        notify('success', 'Proposition IA chargée dans le formulaire. Vérifie-la avant de l’enregistrer.')
      } else {
        notify('warning', `Proposition chargée mais à corriger : ${res.error ?? 'validation incomplète'}`)
      }
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setGenerating(false)
    }
  }

  const submit = async () => {
    if (!name.trim()) {
      notify('warning', 'Donne un nom à la règle.')
      return
    }
    setSubmitting(true)
    try {
      const ok = await onSubmit(buildDraft())
      if (!ok) {
        // le parent a déjà notifié l'erreur
      }
    } finally {
      setSubmitting(false)
    }
  }

  const sectionTitle = (num: string, title: string, hint?: string) => (
    <div className="flex items-center gap-2 mb-3">
      <span
        className="flex h-6 w-6 items-center justify-center rounded-lg text-[11px] font-bold"
        style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}
      >
        {num}
      </span>
      <div>
        <div className="text-[13px] font-semibold" style={{ color: 'var(--text-primary)' }}>{title}</div>
        {hint && <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>{hint}</div>}
      </div>
    </div>
  )

  return (
    <div className="space-y-5">
      {aiUsable ? (
        <div className="rounded-2xl p-4" style={{ background: 'var(--accent-soft)', border: '1px solid color-mix(in srgb, var(--accent) 28%, transparent)' }}>
          <div className="flex items-center gap-2 mb-2 text-[12.5px] font-semibold" style={{ color: 'var(--text-primary)' }}>
            <Sparkles size={15} style={{ color: 'var(--accent)' }} />
            Générer la règle avec l'IA ({ai.provider_label})
          </div>
          <div className="flex flex-col sm:flex-row gap-2">
            <input
              className="input"
              value={aiPrompt}
              onChange={(event) => setAiPrompt(event.target.value)}
              placeholder="Ex. : Classer les factures PDF de plus de 1 Mo dans le dossier Comptabilité"
            />
            <Button variant="primary" icon={Wand2} loading={generating} onClick={() => void generateWithAI()}>
              Proposer
            </Button>
          </div>
          {ai.external && (
            <label className="flex items-start gap-2 mt-2.5 cursor-pointer text-[11.5px]" style={{ color: 'var(--text-secondary)' }}>
              <input type="checkbox" checked={aiConsent} onChange={(event) => setAiConsent(event.target.checked)} className="mt-0.5" />
              <span>
                J'accepte que cette description soit envoyée à {ai.provider_label}. La proposition reste un brouillon non enregistré tant que tu ne valides pas.
              </span>
            </label>
          )}
          <div className="hint mt-1.5">La proposition remplit le formulaire ci-dessous ; tu gardes le contrôle avant l'enregistrement.</div>
        </div>
      ) : (
        <Alert tone="info" title="Génération par IA facultative">
          Aucune IA n'est disponible sur cet ordinateur pour le moment. Le propriétaire de l'installation peut l'activer dans l’espace admin ; tu peux aussi remplir le formulaire manuellement ou partir d'un modèle.
        </Alert>
      )}

      <div>
        {sectionTitle('1', 'Identité de la règle')}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <Field label="Nom de la règle *">
            <input className="input" value={name} maxLength={80} onChange={(event) => setName(event.target.value)} placeholder="Ex. : Classer les PDF entrants" />
          </Field>
          <Field label="Description">
            <input className="input" value={description} maxLength={500} onChange={(event) => setDescription(event.target.value)} placeholder="Rôle de la règle (facultatif)" />
          </Field>
        </div>
      </div>

      <div>
        {sectionTitle('2', 'Déclencheur', 'Quand la règle doit-elle s’exécuter ?')}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <Field label="Type de déclencheur">
            <select className="select" value={triggerType} onChange={(event) => setTriggerType(event.target.value)}>
              <option value="folder.watch">Nouveau fichier dans un dossier surveillé</option>
              <option value="schedule.cron">À heure fixe</option>
              <option value="manual">Manuel uniquement</option>
            </select>
          </Field>
          {triggerType === 'folder.watch' && (
            <Field label="Événements déclencheurs">
              <div className="flex flex-wrap gap-2 pt-1">
                {[
                  { id: 'created', label: 'Fichier créé' },
                  { id: 'moved', label: 'Fichier déplacé ou renommé' },
                  { id: 'modified', label: 'Fichier modifié' },
                ].map((ev) => (
                  <button
                    key={ev.id}
                    type="button"
                    onClick={() => toggleEvent(ev.id)}
                    className="rounded-[var(--radius-control)] px-3 py-2 text-[12px] font-medium"
                    style={{
                      background: events.includes(ev.id) ? 'var(--accent-soft)' : 'var(--bg-elevated)',
                      border: `1px solid ${events.includes(ev.id) ? 'color-mix(in srgb, var(--accent) 40%, transparent)' : 'var(--border-subtle)'}`,
                      color: events.includes(ev.id) ? 'var(--accent)' : 'var(--text-secondary)',
                      cursor: 'pointer',
                    }}
                  >
                    {ev.label}
                  </button>
                ))}
              </div>
            </Field>
          )}
          {triggerType === 'schedule.cron' && (
            <>
              <Field label="Horaire (minute heure jour mois jour-semaine)" hint={`Ici : ${scheduleText(cron)}. Exemples : « 0 9 * * 1-5 » = du lundi au vendredi à 9 h 00, « */15 * * * * » = toutes les 15 minutes.`}>
                <input className="input font-mono-code" value={cron} onChange={(event) => setCron(event.target.value)} placeholder="0 9 * * 1-5" />
              </Field>
              <Field label="Fuseau horaire" hint="Ex. : Europe/Paris, UTC.">
                <input className="input" value={timezone} onChange={(event) => setTimezone(event.target.value)} placeholder="Europe/Paris" />
              </Field>
            </>
          )}
        </div>
      </div>

      <div>
        {sectionTitle('3', 'Conditions (facultatives)', 'La règle ne s’applique que si toutes les conditions remplies sont respectées.')}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <Field label="Extensions" hint="Séparées par des virgules, ex. : .pdf, .docx">
            <input className="input" value={extensions} onChange={(event) => setExtensions(event.target.value)} placeholder=".pdf, .docx" />
          </Field>
          <Field label="Le nom contient">
            <input className="input" value={nameContains} onChange={(event) => setNameContains(event.target.value)} placeholder="Ex. : facture" />
          </Field>
          <Field label="Le nom correspond à (regex)">
            <input className="input font-mono-code" value={nameRegex} onChange={(event) => setNameRegex(event.target.value)} placeholder="Ex. : ^Facture_.*" />
          </Field>
          <Field label="Taille minimale (Mo)">
            <input className="input" type="number" min={0} step="0.1" value={minSizeMb} onChange={(event) => setMinSizeMb(event.target.value)} placeholder="0" />
          </Field>
          <Field label="Taille maximale (Mo)">
            <input className="input" type="number" min={0} step="0.1" value={maxSizeMb} onChange={(event) => setMaxSizeMb(event.target.value)} placeholder="Illimité" />
          </Field>
          <Field label="Plus ancien que (minutes)" hint="Utile pour les règles planifiées : n'agir que sur les fichiers stables.">
            <input className="input" type="number" min={0} step="1" value={olderThan} onChange={(event) => setOlderThan(event.target.value)} placeholder="0" />
          </Field>
          <Field label="Dossier source (condition)">
            <select className="select" value={sourceFolder} onChange={(event) => setSourceFolder(event.target.value)}>
              <option value="">Tous les dossiers surveillés</option>
              {folders.map((folder) => (
                <option key={folder} value={folder}>{folder}</option>
              ))}
            </select>
          </Field>
          <div className="md:col-span-2 flex items-center gap-3 pt-6">
            <Toggle checked={onlyDuplicates} onChange={setOnlyDuplicates} label="Doublons uniquement" />
            <div>
              <div className="text-[12.5px] font-medium" style={{ color: 'var(--text-primary)' }}>Doublons uniquement</div>
              <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>N'agir que sur les fichiers dont le contenu existe déjà ailleurs.</div>
            </div>
          </div>
        </div>
      </div>

      <div>
        {sectionTitle('4', 'Action', 'Une action sûre et réversible (aucune suppression, aucun programme lancé).')}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <Field label="Action à effectuer">
            <select className="select" value={actionType} onChange={(event) => setActionType(event.target.value)}>
              {ACTION_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>{option.label}</option>
              ))}
            </select>
          </Field>

          {actionType === 'organize' && (
            <Field label="Dossier de destination (facultatif)" hint="Vide = classement par catégorie dans le dossier du fichier.">
              <input className="input font-mono-code text-[11.5px]" value={destinationFolder} onChange={(event) => setDestinationFolder(event.target.value)} placeholder="Par catégorie" />
            </Field>
          )}
          {actionType === 'move' && (
            <Field label="Dossier de destination *" hint="Doit rester dans les dossiers surveillés ou un dossier autorisé.">
              <input className="input font-mono-code text-[11.5px]" value={destinationFolder} onChange={(event) => setDestinationFolder(event.target.value)} placeholder="C:\\Users\\…\\Archives" />
            </Field>
          )}
          {actionType === 'rename' && (
            <>
              <Field label="Nouveau nom (facultatif)">
                <input className="input" value={newName} onChange={(event) => setNewName(event.target.value)} placeholder="Laisser vide pour nettoyer le nom" />
              </Field>
              <Field label="Motif (facultatif)" hint="Variables : {name}, {ext}, {date}">
                <input className="input font-mono-code" value={pattern} onChange={(event) => setPattern(event.target.value)} placeholder="{name}_{date}" />
              </Field>
            </>
          )}
          {actionType === 'process_pdf' && (
            <Field label="Pages à extraire (1 à 200)">
              <input className="input" type="number" min={1} max={200} value={maxPages} onChange={(event) => setMaxPages(event.target.value)} />
            </Field>
          )}
          {actionType === 'process_excel' && (
            <Field label="Lignes d'exemple analysées (1 à 100)">
              <input className="input" type="number" min={1} max={100} value={sampleRows} onChange={(event) => setSampleRows(event.target.value)} />
            </Field>
          )}
          {actionType === 'scan_folder' && (
            <Field label="Dossier à scanner (facultatif)">
              <select className="select" value={scanFolder} onChange={(event) => setScanFolder(event.target.value)}>
                <option value="">Dossier du fichier ou premier dossier surveillé</option>
                {folders.map((folder) => (
                  <option key={folder} value={folder}>{folder}</option>
                ))}
              </select>
            </Field>
          )}
          {actionType === 'notify' && (
            <Field label="Message de notification *">
              <input className="input" value={message} maxLength={300} onChange={(event) => setMessage(event.target.value)} placeholder="Ex. : Nouveau fichier reçu" />
            </Field>
          )}
        </div>

        {actionType === 'organize' && (
          <div className="flex flex-wrap gap-x-6 gap-y-1 mt-2">
            <label className="flex items-center gap-2 text-[12px] cursor-pointer" style={{ color: 'var(--text-secondary)' }}>
              <Toggle checked={cleanNames} onChange={setCleanNames} label="Nettoyer les noms" /> Nettoyer les noms
            </label>
            <label className="flex items-center gap-2 text-[12px] cursor-pointer" style={{ color: 'var(--text-secondary)' }}>
              <Toggle checked={detectDuplicates} onChange={setDetectDuplicates} label="Détecter les doublons" /> Détecter les doublons
            </label>
            <label className="flex items-center gap-2 text-[12px] cursor-pointer" style={{ color: 'var(--text-secondary)' }}>
              <Toggle checked={isolateDuplicates} onChange={setIsolateDuplicates} label="Isoler les doublons" /> Isoler dans « Doublons »
            </label>
          </div>
        )}
        {actionType === 'rename' && !newName.trim() && !pattern.trim() && (
          <label className="flex items-center gap-2 mt-2 text-[12px] cursor-pointer" style={{ color: 'var(--text-secondary)' }}>
            <Toggle checked={cleanNames} onChange={setCleanNames} label="Nettoyer le nom" /> Nettoyer automatiquement le nom (sans nouveau nom ni motif)
          </label>
        )}
      </div>

      <div>
        {sectionTitle('5', 'Dossiers et accord', 'Choisis où la règle agit et si elle demande ton accord. Elle ne peut jamais dépasser tes autorisations.')}
        <div className="space-y-3">
          <div>
            <label className="label">Dossiers concernés (aucun = tous les dossiers surveillés)</label>
            <div className="flex flex-wrap gap-2">
              {folders.map((folder) => (
                <button
                  key={folder}
                  type="button"
                  onClick={() => toggleScope(folder)}
                  className="rounded-xl px-3 py-2 text-[11.5px] font-mono-code"
                  style={{
                    background: scopeFolders.includes(folder) ? 'var(--accent-soft)' : 'var(--bg-elevated)',
                    border: `1px solid ${scopeFolders.includes(folder) ? 'color-mix(in srgb, var(--accent) 40%, transparent)' : 'var(--border-subtle)'}`,
                    color: scopeFolders.includes(folder) ? 'var(--accent)' : 'var(--text-secondary)',
                    cursor: 'pointer',
                  }}
                >
                  {folder}
                </button>
              ))}
              {folders.length === 0 && <span className="hint">Aucun dossier surveillé configuré.</span>}
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <Field label="Politique d'autorisation">
              <select className="select" value={policy} onChange={(event) => setPolicy(event.target.value)}>
                <option value="inherit">Respecter mes permissions (recommandé)</option>
                <option value="auto">Exécuter automatiquement dans ces dossiers</option>
              </select>
            </Field>
            <div className="flex items-center gap-3 pt-6">
              <Toggle checked={enabled} onChange={setEnabled} label="Règle activée" />
              <div>
                <div className="text-[12.5px] font-medium" style={{ color: 'var(--text-primary)' }}>Règle activée</div>
                <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>Désactivée, la règle n'est jamais déclenchée automatiquement (mais reste exécutable à la main).</div>
              </div>
            </div>
          </div>
          <Alert tone="warning" title="Politique « Exécuter automatiquement »">
            Elle s'applique uniquement aux actions demandées par cette règle dans ses dossiers. Une permission refusée (ex. accès réseau, suppression, exécution de programme) reste toujours refusée. Laisse « Respecter mes permissions » pour être prévenu avant chaque déplacement ou renommage.
          </Alert>
        </div>
      </div>

      <div>
        <button
          type="button"
          onClick={() => setShowAdvanced((prev) => !prev)}
          className="flex items-center gap-2 text-[12px] font-semibold"
          style={{ color: 'var(--text-secondary)', cursor: 'pointer', background: 'none', border: 'none', padding: 0 }}
        >
          <ChevronDown size={15} style={{ transform: showAdvanced ? 'rotate(180deg)' : 'none', transition: 'transform 0.15s' }} />
          Aperçu de la règle (JSON)
        </button>
        {showAdvanced && (
          <CodeBlock className="mt-2 max-h-64 overflow-y-auto">{JSON.stringify(draft, null, 2)}</CodeBlock>
        )}
      </div>

      {initConditions && Object.keys(initConditions).length > 0 && (
        <div className="hint flex flex-wrap gap-2">
          {Boolean(initConditions.min_size_bytes) && <Badge tone="neutral">Seuil actuel : {formatBytes(Number(initConditions.min_size_bytes))}</Badge>}
          {Boolean(initConditions.max_size_bytes) && <Badge tone="neutral">Plafond actuel : {formatBytes(Number(initConditions.max_size_bytes))}</Badge>}
        </div>
      )}

      <div className="flex flex-wrap items-center justify-end gap-2 pt-2" style={{ borderTop: '1px solid var(--border-subtle)', paddingTop: 16 }}>
        {onCancel && (
          <Button variant="ghost" onClick={onCancel} disabled={submitting}>Annuler</Button>
        )}
        <Button variant="primary" icon={Save} loading={submitting} onClick={() => void submit()}>
          {submitLabel}
        </Button>
      </div>
    </div>
  )
}
