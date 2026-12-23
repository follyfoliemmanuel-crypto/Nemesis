import { DASHBOARD_WIDGETS } from '../navigation/widgets'
import { cn } from '../lib/cn'

export function DashboardPage() {
  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 stagger">
      {DASHBOARD_WIDGETS.map((widget) => {
        const Widget = widget.component
        return (
          <div key={widget.id} className={cn('min-w-0', widget.span)}>
            <Widget />
          </div>
        )
      })}
    </div>
  )
}
