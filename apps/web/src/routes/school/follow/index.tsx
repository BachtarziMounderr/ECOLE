import { createFileRoute } from '@tanstack/react-router'
import { FollowDashboardPage } from '@/features/follow/follow'

export const Route = createFileRoute('/school/follow/')({ component: () => <FollowDashboardPage space="school" /> })
