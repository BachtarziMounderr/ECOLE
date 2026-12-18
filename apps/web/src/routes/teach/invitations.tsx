import { createFileRoute, redirect } from '@tanstack/react-router'
import { useTranslation } from 'react-i18next'
import { PageHeader } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Skeleton } from '@/components/ui/skeleton'
import { InvitationCodes } from '@/features/school/invitation-codes'
import { can, useClassOptions } from '@/features/school/shared'

export const Route = createFileRoute('/teach/invitations')({
  beforeLoad: ({ context }) => {
    if (!can(context.me, 'students.invite')) throw redirect({ to: '/teach' })
  },
  component: InvitationsPage,
})

function InvitationsPage() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const classes = useClassOptions(me)
  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t('school.codes.title')} description={t('teach.codes.description')} />
      {classes.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {classes.isPending ? <Skeleton className="h-32" /> : null}
      {classes.data ? <InvitationCodes classes={classes.data} /> : null}
    </div>
  )
}
