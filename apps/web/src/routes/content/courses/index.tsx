import { useQuery } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { BookOpen, Plus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { PageHeader } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { LevelBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { SelectField } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { PublicationBadge, ScopeBadge } from '@/features/content/badges'
import { CourseDialog } from '@/features/content/course-dialog'
import type { Scope } from '@/features/content/model'
import { languageName } from '@/features/school/shared'
import { api, unwrap } from '@/lib/api'
import { formatDate } from '@/lib/format'

export const Route = createFileRoute('/content/courses/')({ component: CoursesPage })

type Status = 'draft' | 'published' | 'archived'

function CoursesPage() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const [creating, setCreating] = useState(false)
  const [scope, setScope] = useState<Scope | ''>('')
  const [status, setStatus] = useState<Status | ''>('')
  const courses = useQuery({
    queryKey: ['content', 'courses', scope, status],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/content/courses', {
          params: { query: { limit: 100, ...(scope ? { scope } : {}), ...(status ? { status } : {}) } },
        }),
      ),
  })
  const isLibrary = me.role === 'super_admin'
  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        title={isLibrary ? t('content.list.libraryTitle') : t('content.list.title')}
        description={isLibrary ? t('content.list.libraryLead') : t(`content.list.lead.${me.role}`)}
        actions={
          <Button onClick={() => setCreating(true)}>
            <Plus /> {t('content.course.new')}
          </Button>
        }
      />
      <div className="flex flex-wrap gap-4">
        {!isLibrary ? (
          <SelectField label={t('content.course.scope')} value={scope} onChange={(e) => setScope(e.target.value as Scope | '')} className="w-56">
            <option value="">{t('content.list.allScopes')}</option>
            {(['class', 'school', 'global'] as Scope[]).map((s) => (
              <option key={s} value={s}>
                {t(`content.scope.${s}`)}
              </option>
            ))}
          </SelectField>
        ) : null}
        <SelectField label={t('content.list.status')} value={status} onChange={(e) => setStatus(e.target.value as Status | '')} className="w-56">
          <option value="">{t('content.list.allStatuses')}</option>
          {(['draft', 'published', 'archived'] as Status[]).map((s) => (
            <option key={s} value={s}>
              {t(`content.status.${s}`)}
            </option>
          ))}
        </SelectField>
      </div>
      {courses.isPending ? <Skeleton className="h-48" /> : null}
      {courses.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {courses.data?.items.length === 0 ? (
        <div className="border-line-strong flex flex-col items-start gap-3 rounded-[var(--radius-lg)] border border-dashed p-8">
          <BookOpen aria-hidden="true" className="text-muted size-8" />
          <p className="font-medium">{t('content.list.empty')}</p>
          <p className="text-muted max-w-prose text-sm">{t(`content.list.emptyHelp.${me.role}`)}</p>
        </div>
      ) : null}
      {courses.data?.items.length ? (
        <ul className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {courses.data.items.map((c) => (
            <li key={c.id}>
              <Link
                to="/content/courses/$courseId"
                params={{ courseId: c.id }}
                className="border-line bg-surface hover:border-primary/60 focus-visible:outline-primary flex h-full flex-col gap-3 rounded-[var(--radius-lg)] border p-5 transition-colors"
              >
                <span className="flex flex-wrap items-center gap-2">
                  <LevelBadge level={c.cefr_level} />
                  <span className="text-muted text-sm">{languageName(c.language_code)}</span>
                  <ScopeBadge scope={c.scope} />
                  <PublicationBadge status={c.status} />
                </span>
                <span className="font-display text-lg font-semibold">{c.title}</span>
                {c.description ? <span className="text-muted line-clamp-2 text-sm">{c.description}</span> : null}
                <span className="text-muted mt-auto flex flex-col text-sm">
                  <span>{t('content.list.meta', { lessons: c.lesson_count, assignments: c.assignment_count })}</span>
                  <span>
                    {c.owner_name
                      ? t('content.list.byOn', { name: c.owner_name, date: formatDate(c.updated_at) })
                      : t('content.list.updatedOn', { date: formatDate(c.updated_at) })}
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
      {creating ? <CourseDialog me={me} open={creating} onOpenChange={setCreating} /> : null}
    </div>
  )
}
