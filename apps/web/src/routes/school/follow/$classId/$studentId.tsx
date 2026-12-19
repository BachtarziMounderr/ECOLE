import { createFileRoute } from '@tanstack/react-router'
import { StudentFollowPage } from '@/features/follow/follow'

export const Route = createFileRoute('/school/follow/$classId/$studentId')({ component: Page })

function Page() {
  const { classId, studentId } = Route.useParams()
  return <StudentFollowPage space="school" classId={classId} studentId={studentId} />
}
