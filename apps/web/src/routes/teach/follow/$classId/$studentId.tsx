import { createFileRoute } from '@tanstack/react-router'
import { StudentFollowPage } from '@/features/follow/follow'

export const Route = createFileRoute('/teach/follow/$classId/$studentId')({ component: Page })

function Page() {
  const { classId, studentId } = Route.useParams()
  return <StudentFollowPage space="teach" classId={classId} studentId={studentId} />
}
