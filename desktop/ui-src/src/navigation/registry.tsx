import type { ComponentType } from 'react'
import type { LucideIcon } from 'lucide-react'
import {
  Bot,
  BrainCircuit,
  FolderTree,
  History,
  LayoutDashboard,
  ListChecks,
  Plug,
  Settings,
  ShieldCheck,
  Wand2,
  Zap,
  Rocket,
} from 'lucide-react'
import type { PageId } from '../types'
import { DashboardPage } from '../pages/Dashboard'
import { AssistantPage } from '../pages/Assistant'
import { FilesPage } from '../pages/Files'
import { AutomationsPage, RulesPage } from '../pages/Rules'
import { WorkflowsPage } from '../pages/Workflows'
import { PermissionsPage } from '../pages/Permissions'
import { ActivityPage } from '../pages/Activity'
import { AIPage } from '../pages/AI'
import { SettingsPage } from '../pages/Settings'
import { ServicesPage } from '../pages/Services'
import { UpdatesAdminPage } from '../pages/UpdatesAdmin'
import { UpdatesPage } from '../pages/Updates'

export interface PageDefinition {
  id: PageId
  label: string
  subtitle: string
  icon: LucideIcon
  group: string
  component: ComponentType
  showConfirmationBadge?: boolean
}

/** Registre des 13 sections de l'application Desktop. */
export const PAGES: PageDefinition[] = [
  {
    id: 'dashboard',
    label: 'Tableau de bord',
    subtitle: "Vue d'ensemble de votre assistant local",
    icon: LayoutDashboard,
    group: 'Pilotage',
    component: DashboardPage,
  },
  {
    id: 'assistant',
    label: 'Assistant NEMESIS',
    subtitle: 'Dialoguez avec votre assistant — local ou distant selon votre configuration',
    icon: Bot,
    group: 'Pilotage',
    component: AssistantPage,
  },
  {
    id: 'files',
    label: 'Gestion des fichiers',
    subtitle: 'Analysez, classez, renommez et annulez vos opérations de fichiers',
    icon: FolderTree,
    group: 'Automatisation',
    component: FilesPage,
    showConfirmationBadge: true,
  },
  {
    id: 'automations',
    label: 'Automatisations',
    subtitle: 'Surveillance des dossiers, planifications et file locale',
    icon: Zap,
    group: 'Automatisation',
    component: AutomationsPage,
  },
  {
    id: 'workflows',
    label: 'Créateur de workflows',
    subtitle: 'Des modèles prêts à l’emploi pour créer vos règles guidées',
    icon: Wand2,
    group: 'Automatisation',
    component: WorkflowsPage,
  },
  {
    id: 'rules',
    label: 'Gestion des règles',
    subtitle: 'Créez, modifiez, activez et testez vos règles locales',
    icon: ListChecks,
    group: 'Automatisation',
    component: RulesPage,
  },
  {
    id: 'permissions',
    label: 'Permissions',
    subtitle: 'Contrôlez ce que NEMESIS peut faire, avec trois niveaux de décision',
    icon: ShieldCheck,
    group: 'Sécurité & suivi',
    component: PermissionsPage,
    showConfirmationBadge: true,
  },
  {
    id: 'activity',
    label: 'Historique et activités',
    subtitle: 'Journal local, exécutions, lots et confirmations',
    icon: History,
    group: 'Sécurité & suivi',
    component: ActivityPage,
    showConfirmationBadge: true,
  },
  {
    id: 'ai',
    label: 'Intelligence artificielle',
    subtitle: 'IA facultative : aucune par défaut, Ollama local ou fournisseurs distants',
    icon: BrainCircuit,
    group: 'Système',
    component: AIPage,
  },
  {
    id: 'settings',
    label: 'Paramètres',
    subtitle: 'Dossiers surveillés, thème, sauvegardes et données locales',
    icon: Settings,
    group: 'Système',
    component: SettingsPage,
  },
  {
    id: 'services',
    label: 'Services et extensions',
    subtitle: 'Mode connecté facultatif, mises à jour et état des modules',
    icon: Plug,
    group: 'Système',
    component: ServicesPage,
  },
  {
    id: 'updates',
    label: 'Mises à jour',
    subtitle: 'Vérifier et gérer les nouvelles versions de NEMESIS',
    icon: Zap,
    group: 'Système',
    component: UpdatesPage,
  },
  {
    id: 'updates-admin',
    label: 'Mises à jour (Admin)',
    subtitle: 'Publier et gérer les versions de l\'application',
    icon: Rocket,
    group: 'Administration',
    component: UpdatesAdminPage,
  },
]

export const NAV_GROUPS: Array<{ id: string; label: string; pages: PageDefinition[] }> = (() => {
  const order: string[] = []
  const groups: Record<string, PageDefinition[]> = {}
  for (const page of PAGES) {
    if (!groups[page.group]) {
      groups[page.group] = []
      order.push(page.group)
    }
    groups[page.group].push(page)
  }
  return order.map((label) => ({ id: label.toLowerCase(), label, pages: groups[label] }))
})()

export function getPage(id: PageId): PageDefinition {
  return PAGES.find((page) => page.id === id) || PAGES[0]
}
