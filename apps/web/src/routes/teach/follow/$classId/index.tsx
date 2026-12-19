import { createFileRoute } from '@tanstack/react-router'
import { ClassFollowPage } from '@/features/follow/follow'

export const Route = createFileRoute('/teach/follow/$classId/')({ component: Page })

function Page() {
  const { classId } = Route.useParams()
  return <ClassFollowPage space="teach" classId={classId} />
}
