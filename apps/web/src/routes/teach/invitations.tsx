import { createFileRoute } from '@tanstack/react-router'
import { Plus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { PageHeader } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { InvitationCodes } from '@/features/school/invitation-codes'
import { useClassOptions } from '@/features/school/shared'
import { CreateCourseDialog, invitableClasses } from '@/features/teach/invite'

export const Route = createFileRoute('/teach/invitations')({ component: InvitationsPage })

/** Invitation codes and links of the classes the teacher may invite to (DEC-084): those they
 * opened, or all of theirs with the `students.invite` permission. */
function InvitationsPage() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const classes = useClassOptions(me)
  const [creating, setCreating] = useState(false)
  const invitable = invitableClasses(me, classes.data ?? [])
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('school.codes.title')}
        description={t('teach.codes.description')}
        actions={
          <Button onClick={() => setCreating(true)}>
            <Plus /> {t('teach.create.cta')}
          </Button>
        }
      />
      {classes.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {classes.isPending ? <Skeleton className="h-32" /> : null}
      {classes.isSuccess && invitable.length === 0 ? <Alert tone="info">{t('teach.invite.none')}</Alert> : null}
      {invitable.length ? <InvitationCodes classes={invitable} /> : null}
      {creating ? <CreateCourseDialog me={me} onClose={() => setCreating(false)} /> : null}
    </div>
  )
}
