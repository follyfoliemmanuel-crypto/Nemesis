import type { ComponentType } from 'react'
import {
  ActivityChartWidget,
  ConfirmationsWidget,
  HeroWidget,
  RecentActivityWidget,
  RulesOverviewWidget,
  StatsWidget,
  SystemStatusWidget,
} from '../pages/dashboard-widgets'

export interface DashboardWidget {
  id: string
  span: string
  component: ComponentType
}

/** Registre des widgets du tableau de bord : ajouter un widget = ajouter une entrée ici. */
export const DASHBOARD_WIDGETS: DashboardWidget[] = [
  { id: 'hero', span: 'xl:col-span-8', component: HeroWidget },
  { id: 'system', span: 'xl:col-span-4', component: SystemStatusWidget },
  { id: 'stats', span: 'xl:col-span-12', component: StatsWidget },
  { id: 'activity-chart', span: 'xl:col-span-7', component: ActivityChartWidget },
  { id: 'confirmations', span: 'xl:col-span-5', component: ConfirmationsWidget },
  { id: 'recent-activity', span: 'xl:col-span-7', component: RecentActivityWidget },
  { id: 'rules-overview', span: 'xl:col-span-5', component: RulesOverviewWidget },
]
