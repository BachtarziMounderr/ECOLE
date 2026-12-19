import { createFileRoute } from '@tanstack/react-router'
import { FollowDashboardPage } from '@/features/follow/follow'

export const Route = createFileRoute('/teach/follow/')({ component: () => <FollowDashboardPage space="teach" /> })
