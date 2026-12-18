import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Section } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { LevelBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/field'
import { Skeleton } from '@/components/ui/skeleton'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { PublicationBadge } from './badges'
import type { LibraryCourse } from './model'

const libraryKey = (schoolId: string) => ['platform', 'school', schoolId, 'library']

/** REQ-SA-008 / ADM-005: the super-admin chooses which platform library courses a school's
 * staff may use and copy. Revoking keeps the copies a school already made. */
export function LibraryGrants({ schoolId }: { schoolId: string }) {
  const { t } = useTranslation()
  const key = libraryKey(schoolId)
  const library = useQuery({
    queryKey: key,
    queryFn: () => unwrap(api.GET('/api/v1/platform/schools/{school_id}/library', { params: { path: { school_id: schoolId } } })),
  })
  return (
    <Section title={t('content.libraryGrants.title')} description={t('content.libraryGrants.help')}>
      {library.isPending ? (
        <Skeleton className="h-32" />
      ) : library.isError ? (
        <Alert tone="error">{t('common.loadError')}</Alert>
      ) : library.data.length === 0 ? (
        <p className="border-line-strong text-muted rounded-[var(--radius-md)] border border-dashed p-6">
          {t('content.libraryGrants.empty')}{' '}
          <Link to="/content/courses" className="text-primary font-medium underline underline-offset-4">
            {t('content.list.libraryTitle')}
          </Link>
        </p>
      ) : (
        <Grants key={library.dataUpdatedAt} schoolId={schoolId} courses={library.data} />
      )}
    </Section>
  )
}

function Grants({ schoolId, courses }: { schoolId: string; courses: LibraryCourse[] }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [granted, setGranted] = useState<Set<string>>(() => new Set(courses.filter((c) => c.granted).map((c) => c.id)))
  const save = useMutation({
    mutationFn: () => unwrap(api.PUT('/api/v1/platform/schools/{school_id}/library', { params: { path: { school_id: schoolId } }, body: { course_ids: [...granted] } })),
    onSuccess: (data) => {
      queryClient.setQueryData(libraryKey(schoolId), data)
      toast.success(t('content.libraryGrants.saved'))
    },
  })
  const dirty = courses.some((c) => c.granted !== granted.has(c.id))
  return (
    <div className="border-line bg-surface flex flex-col gap-4 rounded-[var(--radius-md)] border p-5">
      <ul className="flex flex-col gap-3">
        {courses.map((c) => (
          <li key={c.id} className="flex flex-wrap items-center gap-3">
            <Checkbox
              label={c.title}
              checked={granted.has(c.id)}
              onChange={(e) =>
                setGranted((s) => {
                  const next = new Set(s)
                  if (e.target.checked) next.add(c.id)
                  else next.delete(c.id)
                  return next
                })
              }
            />
            <LevelBadge level={c.cefr_level} />
            <span className="text-muted text-sm">{c.language_code.toUpperCase()}</span>
            <PublicationBadge status={c.status} />
          </li>
        ))}
      </ul>
      {save.isError ? <Alert tone="error">{errorMessage(save.error, t)}</Alert> : null}
      <div>
        <Button loading={save.isPending} disabled={!dirty} onClick={() => save.mutate()}>
          {t('common.save')}
        </Button>
      </div>
    </div>
  )
}
