import { createFileRoute } from '@tanstack/react-router'
import { NotificationsPage } from '@/features/notifications/page'

export const Route = createFileRoute('/platform/notifications')({ component: Notifications })

function Notifications() {
  const { me } = Route.useRouteContext()
  return <NotificationsPage timeZone={me.timezone} learner={false} />
}
