import { useInfiniteQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { useDeferredValue, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Table } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { LevelBadge, StatusBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { TextField } from '@/components/ui/field'
import { SelectField } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { api, unwrap } from '@/lib/api'
import { formatDate } from '@/lib/format'
import { className, type ClassOut } from './shared'

type MembershipFilter = '' | 'active' | 'left'

export function StudentsList({
  classes,
  withDetail,
  initialClassId,
}: {
  classes: ClassOut[]
  withDetail: boolean
  initialClassId?: string
}) {
  const { t } = useTranslation()
  const [search, setSearch] = useState('')
  const [classId, setClassId] = useState(initialClassId ?? '')
  const [status, setStatus] = useState<MembershipFilter>('active')
  const q = useDeferredValue(search.trim())
  const query = useInfiniteQuery({
    queryKey: ['school', 'students', { q, classId, status }],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      unwrap(
        api.GET('/api/v1/school/students', {
          params: {
            query: { limit: 25, cursor: pageParam, q: q || undefined, class_id: classId || undefined, status: status || undefined },
          },
        }),
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })
  const students = query.data?.pages.flatMap((p) => p.items) ?? []
  const filtered = Boolean(q || classId)

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end gap-4">
        <TextField
          label={t('school.students.search')}
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="w-full max-w-sm"
        />
        <SelectField label={t('school.students.class')} value={classId} onChange={(e) => setClassId(e.target.value)} className="w-64">
          <option value="">{t('common.all')}</option>
          {classes.map((c) => (
            <option key={c.id} value={c.id}>
              {className(c)}
            </option>
          ))}
        </SelectField>
        {withDetail ? (
          <SelectField
            label={t('school.students.membership')}
            value={status}
            onChange={(e) => setStatus(e.target.value as MembershipFilter)}
            className="w-48"
          >
            <option value="active">{t('school.students.membershipActive')}</option>
            <option value="left">{t('school.students.membershipLeft')}</option>
            <option value="">{t('common.all')}</option>
          </SelectField>
        ) : null}
      </div>
      {query.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {query.isPending ? <Skeleton className="h-48" /> : null}
      {query.isSuccess && students.length === 0 ? (
        <p className="border-line-strong text-muted rounded-[var(--radius-md)] border border-dashed p-6">
          {filtered ? t('school.students.emptyFiltered') : t('school.students.empty')}
        </p>
      ) : null}
      {students.length ? (
        <Table label={t('school.students.title')}>
          <thead>
            <tr>
              <th scope="col">{t('school.person.name')}</th>
              <th scope="col">{t('school.students.classes')}</th>
              <th scope="col">{t('school.students.account')}</th>
              <th scope="col">{t('school.students.lastActivity')}</th>
            </tr>
          </thead>
          <tbody>
            {students.map((s) => (
              <tr key={s.id} className="hover:bg-sunken/60">
                <td>
                  {withDetail ? (
                    <Link
                      to="/school/students/$studentId"
                      params={{ studentId: s.id }}
                      className="text-primary font-medium underline-offset-4 hover:underline"
                    >
                      {s.first_name} {s.last_name}
                    </Link>
                  ) : (
                    <span className="font-medium">
                      {s.first_name} {s.last_name}
                    </span>
                  )}
                  <div className="text-muted text-xs">
                    {s.email}
                    {s.student_number ? ` · ${s.student_number}` : ''}
                  </div>
                </td>
                <td>
                  <ul className="flex flex-wrap gap-1.5">
                    {s.classes.map((c) => (
                      <li key={c.id} className="flex items-center gap-1.5">
                        <LevelBadge level={c.cefr_level} /> <span>{c.name}</span>
                      </li>
                    ))}
                    {s.classes.length === 0 ? <li className="text-muted">{t('school.students.noClass')}</li> : null}
                  </ul>
                </td>
                <td>
                  {s.membership_status === 'left' ? (
                    <StatusBadge status="archived" label={t('school.students.membershipLeft')} />
                  ) : (
                    <StatusBadge status={s.status} label={t(`status.user_${s.status}`)} />
                  )}
                </td>
                <td>{s.last_activity_at ? formatDate(s.last_activity_at) : t('common.never')}</td>
              </tr>
            ))}
          </tbody>
        </Table>
      ) : null}
      {query.hasNextPage ? (
        <Button variant="secondary" className="self-start" loading={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()}>
          {t('common.loadMore')}
        </Button>
      ) : null}
    </div>
  )
}
