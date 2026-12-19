import { createFileRoute } from '@tanstack/react-router'
import { ClassFollowPage } from '@/features/follow/follow'

export const Route = createFileRoute('/school/follow/$classId/')({ component: Page })

function Page() {
  const { classId } = Route.useParams()
  return <ClassFollowPage space="school" classId={classId} />
}
