import { useState } from 'react'
import type { LucideIcon } from 'lucide-react'
import {
  Bell,
  CalendarClock,
  Copy,
  FileSpreadsheet,
  FileText,
  FolderTree,
  Image,
  ListChecks,
  Plus,
  Sparkles,
  Wand2,
} from 'lucide-react'
import { call } from '../lib/bridge'
import { errMessage, useApp } from '../lib/app-context'
import type { Rule, RuleDraft } from '../types'
import { Badge, Button, Card, CardTitle } from '../components/ui'
import { RuleEditor } from '../components/RuleEditor'
import { cn } from '../lib/cn'

interface Template {
  id: string
  title: string
  description: string
  icon: LucideIcon
  rule?: Partial<Rule>
}

const TEMPLATES: Template[] = [
  {
    id: 'blank',
    title: 'Partir de zéro',
    description: 'Formulaire vierge pour composer votre règle sur mesure.',
    icon: Plus,
  },
  {
    id: 'pdf',
    title: 'Classer les PDF entrants',
    description: 'Déplace les nouveaux PDF par catégorie, nettoie les noms et isole les doublons.',
    icon: FileText,
    rule: {
      name: 'Classer les PDF entrants',
      description: 'Range automatiquement les nouveaux PDF dans le dossier du dossier surveillé.',
      trigger_type: 'folder.watch',
      trigger: { events: ['created', 'moved'] },
      conditions: { extensions: ['.pdf'] },
      action_type: 'organize',
      action: { clean_names: true, detect_duplicates: true, isolate_duplicates: true },
      scope: { folders: [] },
      policy: 'inherit',
      enabled: true,
    },
  },
  {
    id: 'images',
    title: 'Trier les images',
    description: 'Range les photos et captures dès leur arrivée dans le dossier surveillé.',
    icon: Image,
    rule: {
      name: 'Trier les images entrantes',
      description: 'Range les nouveaux fichiers image par catégorie.',
      trigger_type: 'folder.watch',
      trigger: { events: ['created', 'moved'] },
      conditions: { extensions: ['.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp'] },
      action_type: 'organize',
      action: { clean_names: true, detect_duplicates: true, isolate_duplicates: true },
      scope: { folders: [] },
      policy: 'inherit',
      enabled: true,
    },
  },
  {
    id: 'excel',
    title: 'Analyser les classeurs Excel',
    description: 'Génère un rapport local (feuilles, en-têtes, lignes) pour chaque nouveau .xlsx.',
    icon: FileSpreadsheet,
    rule: {
      name: 'Analyser les nouveaux classeurs Excel',
      description: 'Produit un rapport d’analyse pour chaque classeur Excel déposé.',
      trigger_type: 'folder.watch',
      trigger: { events: ['created', 'moved'] },
      conditions: { extensions: ['.xlsx', '.xlsm'] },
      action_type: 'process_excel',
      action: { sample_rows: 5 },
      scope: { folders: [] },
      policy: 'inherit',
      enabled: true,
    },
  },
  {
    id: 'pdf-analyze',
    title: 'Analyser les PDF entrants',
    description: 'Extrait les métadonnées et un aperçu texte des nouveaux PDF dans un rapport local.',
    icon: FileSpreadsheet,
    rule: {
      name: 'Analyser les nouveaux PDF',
      description: 'Extrait le texte et les métadonnées des PDF entrants.',
      trigger_type: 'folder.watch',
      trigger: { events: ['created', 'moved'] },
      conditions: { extensions: ['.pdf'] },
      action_type: 'process_pdf',
      action: { max_pages: 10 },
      scope: { folders: [] },
      policy: 'inherit',
      enabled: true,
    },
  },
  {
    id: 'duplicates',
    title: 'Isoler les doublons',
    description: "Repère les fichiers identiques par empreinte SHA-256 et les range dans « Doublons ».",
    icon: Copy,
    rule: {
      name: 'Isoler les doublons',
      description: 'Déplace les fichiers en double (même SHA-256) dans le sous-dossier Doublons.',
      trigger_type: 'folder.watch',
      trigger: { events: ['created', 'moved'] },
      conditions: { only_duplicates: true },
      action_type: 'organize',
      action: { clean_names: true, detect_duplicates: true, isolate_duplicates: true },
      scope: { folders: [] },
      policy: 'inherit',
      enabled: true,
    },
  },
  {
    id: 'evening',
    title: 'Rangement planifié du soir',
    description: "Chaque jour de semaine à 18h30, range les fichiers de plus d'une journée.",
    icon: CalendarClock,
    rule: {
      name: 'Rangement planifié du soir',
      description: 'Classe les fichiers stables du dossier surveillé en fin de journée.',
      trigger_type: 'schedule.cron',
      trigger: { cron: '30 18 * * 1-5', timezone: 'Europe/Paris' },
      conditions: { older_than_minutes: 1440 },
      action_type: 'organize',
      action: { clean_names: true, detect_duplicates: true, isolate_duplicates: true },
      scope: { folders: [] },
      policy: 'inherit',
      enabled: true,
    },
  },
  {
    id: 'notify',
    title: 'Notification quotidienne',
    description: 'Ajoute une notification dans le journal local chaque jour à 18h00.',
    icon: Bell,
    rule: {
      name: 'Notification de fin de journée',
      description: 'Rappelle que la journée est terminée.',
      trigger_type: 'schedule.cron',
      trigger: { cron: '0 18 * * *', timezone: 'Europe/Paris' },
      conditions: {},
      action_type: 'notify',
      action: { message: 'Journée terminée : pensez à vérifier vos dossiers surveillés.' },
      scope: { folders: [] },
      policy: 'inherit',
      enabled: true,
    },
  },
]

export function WorkflowsPage() {
  const { boot, refresh, notify, navigate } = useApp()
  const folders = boot.dashboard.watcher.watched_folders
  const [selectedId, setSelectedId] = useState('pdf')
  const [resetCounter, setResetCounter] = useState(0)
  const selected = TEMPLATES.find((t) => t.id === selectedId) || TEMPLATES[0]

  const save = async (draft: RuleDraft): Promise<boolean> => {
    try {
      const created = await call<Rule>('create_rule', draft)
      notify('success', `Workflow « ${created.name} » créé. Retrouvez-le dans Gestion des règles.`)
      await refresh()
      setResetCounter((value) => value + 1)
      return true
    } catch (e) {
      notify('error', errMessage(e))
      return false
    }
  }

  return (
    <div className="space-y-4">
      <div className="hero-card p-6">
        <div className="orb" style={{ width: 220, height: 220, right: -40, top: -110, background: 'rgba(109,74,255,0.42)' }} />
        <div className="relative flex flex-col lg:flex-row lg:items-center gap-5">
          <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl" style={{ background: 'var(--gradient-brand)', color: '#fff', boxShadow: 'var(--shadow-glow)' }}>
            <Wand2 size={22} />
          </span>
          <div className="flex-1 min-w-0">
            <h1 className="text-xl font-bold" style={{ color: 'var(--text-primary)' }}>Créateur de workflows</h1>
            <p className="text-[13px] mt-1 max-w-3xl leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
              Choisissez un modèle, ajustez les conditions et l'action, puis enregistrez. Chaque workflow devient une règle locale
              exécutée par NEMESIS, même sans Internet. Vous pouvez aussi le décrire en français et laisser l'IA préparer un brouillon.
            </p>
            <div className="flex flex-wrap gap-2 mt-3">
              <Badge tone="violet" icon={FolderTree}>{folders.length} dossier(s) surveillé(s)</Badge>
              <Badge tone="info" icon={ListChecks}>{boot.rules.length} règle(s) existante(s)</Badge>
              <Badge tone={boot.ai.available && Boolean(boot.ai.provider) && boot.ai.provider !== 'none' ? 'success' : 'neutral'} icon={Sparkles}>
                {!boot.ai.provider || boot.ai.provider === 'none' ? 'IA facultative non configurée' : `IA : ${boot.ai.provider_label}`}
              </Badge>
            </div>
          </div>
          <Button icon={ListChecks} onClick={() => navigate('rules')}>Voir toutes les règles</Button>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div className="xl:col-span-4">
          <Card className="h-full">
            <CardTitle title="1. Choisir un modèle" subtitle="Un point de départ modifiable à volonté." icon={Sparkles} />
            <div className="space-y-2">
              {TEMPLATES.map((template) => {
                const Icon = template.icon
                const active = template.id === selectedId
                return (
                  <button
                    key={template.id}
                    type="button"
                    onClick={() => { setSelectedId(template.id); setResetCounter((v) => v + 1) }}
                    className={cn('w-full text-left rounded-xl px-3.5 py-3 flex items-start gap-3 transition-all')}
                    style={{
                      background: active ? 'var(--accent-soft)' : 'var(--bg-elevated)',
                      border: `1px solid ${active ? 'color-mix(in srgb, var(--accent) 42%, transparent)' : 'var(--border-subtle)'}`,
                      cursor: 'pointer',
                    }}
                  >
                    <span
                      className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg"
                      style={{ background: active ? 'var(--gradient-brand)' : 'var(--bg-surface)', color: active ? '#fff' : 'var(--text-secondary)' }}
                    >
                      <Icon size={16} />
                    </span>
                    <span className="min-w-0">
                      <span className="block text-[13px] font-semibold" style={{ color: 'var(--text-primary)' }}>{template.title}</span>
                      <span className="block text-[11.5px] mt-0.5 leading-snug" style={{ color: 'var(--text-secondary)' }}>{template.description}</span>
                    </span>
                  </button>
                )
              })}
            </div>
          </Card>
        </div>

        <div className="xl:col-span-8">
          <Card>
            <CardTitle
              title={`2. Ajuster le workflow${selected.id !== 'blank' ? ` — ${selected.title}` : ''}`}
              subtitle="Le formulaire est prérempli à partir du modèle. Rien n'est enregistré avant votre validation."
              icon={Wand2}
            />
            <RuleEditor
              key={`${selected.id}-${resetCounter}`}
              initial={selected.rule}
              folders={folders}
              onSubmit={save}
              submitLabel="Créer le workflow"
            />
          </Card>
        </div>
      </div>
    </div>
  )
}
