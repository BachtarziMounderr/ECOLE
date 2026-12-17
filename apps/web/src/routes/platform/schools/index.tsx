import { useInfiniteQuery } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { Plus } from 'lucide-react'
import { useDeferredValue, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { PageHeader, Table } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { StatusBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { TextField } from '@/components/ui/field'
import { SelectField } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { CreateSchoolDialog } from '@/features/platform/create-school-dialog'
import { api, unwrap } from '@/lib/api'
import { formatDate, formatNumber } from '@/lib/format'

export const Route = createFileRoute('/platform/schools/')({ component: SchoolsPage })

type StatusFilter = '' | 'active' | 'suspended' | 'archived'

function SchoolsPage() {
  const { t } = useTranslation()
  const [creating, setCreating] = useState(false)
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState<StatusFilter>('')
  const q = useDeferredValue(search.trim())
  const query = useInfiniteQuery({
    queryKey: ['platform', 'schools', { q, status }],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      unwrap(
        api.GET('/api/v1/platform/schools', {
          params: { query: { limit: 25, cursor: pageParam, q: q || undefined, status: status || undefined } },
        }),
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })
  const schools = query.data?.pages.flatMap((p) => p.items) ?? []
  const filtered = Boolean(q || status)

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('platform.schools.title')}
        description={t('platform.schools.description')}
        actions={
          <Button onClick={() => setCreating(true)}>
            <Plus /> {t('platform.schools.create')}
          </Button>
        }
      />
      <div className="flex flex-wrap items-end gap-4">
        <TextField
          label={t('platform.schools.searchLabel')}
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="w-full max-w-sm"
        />
        <SelectField
          label={t('platform.schools.statusFilter')}
          value={status}
          onChange={(e) => setStatus(e.target.value as StatusFilter)}
          className="w-48"
        >
          <option value="">{t('common.all')}</option>
          <option value="active">{t('status.active')}</option>
          <option value="suspended">{t('status.suspended')}</option>
          <option value="archived">{t('status.archived')}</option>
        </SelectField>
      </div>
      {query.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {query.isPending ? <Skeleton className="h-48" /> : null}
      {query.isSuccess && schools.length === 0 ? (
        <p className="border-line-strong text-muted rounded-[var(--radius-md)] border border-dashed p-6">
          {filtered ? t('platform.schools.empty') : t('platform.schools.emptyAll')}
        </p>
      ) : null}
      {schools.length > 0 ? (
        <Table label={t('platform.schools.title')}>
          <thead>
            <tr>
              <th scope="col">{t('platform.schools.name')}</th>
              <th scope="col">{t('platform.schools.statusFilter')}</th>
              <th scope="col" className="text-end">{t('platform.schools.students')}</th>
              <th scope="col" className="text-end">{t('platform.schools.teachers')}</th>
              <th scope="col">{t('platform.schools.created')}</th>
            </tr>
          </thead>
          <tbody>
            {schools.map((s) => (
              <tr key={s.id} className="hover:bg-sunken/60">
                <td>
                  <Link
                    to="/platform/schools/$schoolId"
                    params={{ schoolId: s.id }}
                    className="text-primary font-medium underline-offset-4 hover:underline"
                  >
                    {s.name}
                  </Link>
                  <div className="text-muted font-mono text-xs">{s.slug}</div>
                </td>
                <td>
                  <StatusBadge status={s.status} label={t(`status.${s.status}`)} />
                </td>
                <td className="text-end tabular-nums">{formatNumber(s.students_count)}</td>
                <td className="text-end tabular-nums">{formatNumber(s.teachers_count)}</td>
                <td>{formatDate(s.created_at)}</td>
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
      <CreateSchoolDialog open={creating} onOpenChange={setCreating} />
    </div>
  )
}
