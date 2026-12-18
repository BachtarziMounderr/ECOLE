import { createFileRoute, Link } from '@tanstack/react-router'
import { FileSpreadsheet, UserPlus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { PageHeader } from '@/components/layout/page'
import { Button } from '@/components/ui/button'
import { AddStudentDialog } from '@/features/school/add-student-dialog'
import { useClassOptions } from '@/features/school/shared'
import { StudentsList } from '@/features/school/students-list'

export const Route = createFileRoute('/school/students/')({ component: StudentsPage })

function StudentsPage() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const classes = useClassOptions(me)
  const [adding, setAdding] = useState(false)
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('school.students.title')}
        description={t('school.students.description')}
        actions={
          <>
            <Button asChild variant="secondary">
              <Link to="/school/imports">
                <FileSpreadsheet /> {t('school.dashboard.import')}
              </Link>
            </Button>
            <Button onClick={() => setAdding(true)} disabled={!classes.data}>
              <UserPlus /> {t('school.students.add')}
            </Button>
          </>
        }
      />
      <StudentsList classes={classes.data ?? []} withDetail />
      {adding && classes.data ? <AddStudentDialog open onOpenChange={setAdding} classes={classes.data} /> : null}
    </div>
  )
}
