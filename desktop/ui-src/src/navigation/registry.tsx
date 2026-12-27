import type { ComponentType } from 'react'
import type { PageId } from '../types'
import { HomePage } from '../pages/Home'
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

export interface PageDefinition {
  id: PageId
  /** Nom dans les sous-onglets de la section. */
  tab: string
  title: string
  subtitle: string
  component: ComponentType
}

export interface SectionDefinition {
  id: string
  label: string
  pages: PageDefinition[]
}

const page = (id: PageId, tab: string, title: string, subtitle: string, component: ComponentType): PageDefinition => ({
  id,
  tab,
  title,
  subtitle,
  component,
})

/** Sections de la barre du haut. La dernière (réglages) est affichée comme une icône. */
export const SECTIONS: SectionDefinition[] = [
  {
    id: 'home',
    label: 'Accueil',
    pages: [
      page('home', 'Demander', '', '', HomePage),
      page('assistant', 'Discuter avec l’IA', 'Discuter avec l’IA', 'Pose une question. L’IA répond par écrit, elle n’agit pas sur tes fichiers.', AssistantPage),
    ],
  },
  {
    id: 'files',
    label: 'Fichiers',
    pages: [page('files', 'Fichiers', 'Fichiers', 'Analyser, ranger, renommer, et annuler si besoin.', FilesPage)],
  },
  {
    id: 'automations',
    label: 'Automatisations',
    pages: [
      page('automations', 'En cours', 'Automatisations', 'Ce que NEMESIS fait tout seul sur ce PC.', AutomationsPage),
      page('rules', 'Mes règles', 'Mes règles', 'Créer, modifier, activer et tester tes règles.', RulesPage),
      page('workflows', 'Modèles', 'Modèles', 'Des automatisations prêtes à adapter.', WorkflowsPage),
    ],
  },
  {
    id: 'permissions',
    label: 'Autorisations',
    pages: [page('permissions', 'Autorisations', 'Autorisations', 'Tu décides de ce que NEMESIS a le droit de faire.', PermissionsPage)],
  },
  {
    id: 'activity',
    label: 'Historique',
    pages: [
      page('activity', 'Journal', 'Historique', 'Tout ce qui a été fait sur ce PC.', ActivityPage),
      page('overview', 'Vue d’ensemble', 'Vue d’ensemble', 'Les chiffres de ton assistant.', DashboardPage),
    ],
  },
  {
    id: 'settings',
    label: 'Réglages',
    pages: [
      page('settings', 'Général', 'Réglages', 'Dossiers, apparence et démarrage.', SettingsPage),
      page('ai', 'IA', 'Intelligence artificielle', 'Tes préférences. Les clés et fournisseurs sont gérés par l’administrateur.', AIPage),
      page('services', 'Services', 'Services', 'Ce qui fonctionne en local, et ce qui utilise Internet.', ServicesPage),
    ],
  },
]

export const PAGES: PageDefinition[] = SECTIONS.flatMap((section) => section.pages)

export function getPage(id: PageId): PageDefinition {
  return PAGES.find((item) => item.id === id) || PAGES[0]
}

export function getSection(id: PageId): SectionDefinition {
  return SECTIONS.find((section) => section.pages.some((item) => item.id === id)) || SECTIONS[0]
}
