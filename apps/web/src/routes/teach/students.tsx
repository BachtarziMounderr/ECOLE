import { createFileRoute } from '@tanstack/react-router'
import { UserPlus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { PageHeader } from '@/components/layout/page'
import { Button } from '@/components/ui/button'
import { AddStudentDialog } from '@/features/school/add-student-dialog'
import { can, useClassOptions } from '@/features/school/shared'
import { StudentsList } from '@/features/school/students-list'

export const Route = createFileRoute('/teach/students')({ component: StudentsPage })

function StudentsPage() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const classes = useClassOptions(me)
  const [adding, setAdding] = useState(false)
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('teach.students.title')}
        description={t('teach.students.description')}
        actions={
          can(me, 'students.create') ? (
            <Button onClick={() => setAdding(true)} disabled={!classes.data?.length}>
              <UserPlus /> {t('school.students.add')}
            </Button>
          ) : null
        }
      />
      <StudentsList classes={classes.data ?? []} withDetail={false} />
      {adding && classes.data ? <AddStudentDialog open onOpenChange={setAdding} classes={classes.data} /> : null}
    </div>
  )
}
