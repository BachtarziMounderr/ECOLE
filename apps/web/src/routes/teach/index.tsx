import { createFileRoute } from '@tanstack/react-router'
import { useTranslation } from 'react-i18next'
import { PageHeader, Section } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { LevelBadge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/skeleton'
import { languageName, useClassOptions } from '@/features/school/shared'

export const Route = createFileRoute('/teach/')({ component: Home })

function Home() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const classes = useClassOptions(me)
  return (
    <div className="flex flex-col gap-8">
      <PageHeader title={t('home.staff.hello', { name: me.first_name })} description={t('teach.home.description')} />
      <Section title={t('teach.home.classes')}>
        {classes.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
        {classes.isPending ? <Skeleton className="h-32" /> : null}
        {classes.data?.length === 0 ? (
          <p className="border-line-strong text-muted rounded-[var(--radius-md)] border border-dashed p-6">{t('teach.home.noClass')}</p>
        ) : null}
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {classes.data?.map((c) => (
            <li key={c.id} className="border-line bg-surface flex flex-col gap-2 rounded-[var(--radius-md)] border p-4">
              <div className="flex items-center gap-2">
                <LevelBadge level={c.cefr_level} />
                <span className="text-muted text-sm">{languageName(c.language_code)}</span>
              </div>
              <h3 className="font-display text-lg font-semibold">{c.name}</h3>
              <p className="text-muted text-sm">
                {t('teach.home.students', { count: c.students_count })}
                {c.groups.length ? ` · ${t('school.classes.groupsCount', { count: c.groups.length })}` : ''}
              </p>
            </li>
          ))}
        </ul>
      </Section>
    </div>
  )
}
