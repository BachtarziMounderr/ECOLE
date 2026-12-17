import { useInfiniteQuery } from '@tanstack/react-query'
import { createFileRoute } from '@tanstack/react-router'
import { useDeferredValue, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { PageHeader, Table } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { TextField } from '@/components/ui/field'
import { Skeleton } from '@/components/ui/skeleton'
import { api, unwrap } from '@/lib/api'
import { formatDateTime } from '@/lib/format'

export const Route = createFileRoute('/platform/audit')({ component: AuditPage })

function AuditPage() {
  const { t } = useTranslation()
  const [action, setAction] = useState('')
  const deferred = useDeferredValue(action.trim())
  const query = useInfiniteQuery({
    queryKey: ['platform', 'audit', deferred],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      unwrap(api.GET('/api/v1/platform/audit-logs', { params: { query: { limit: 50, cursor: pageParam, action: deferred || undefined } } })),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })
  const items = query.data?.pages.flatMap((p) => p.items) ?? []
  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t('platform.audit.title')} description={t('platform.audit.description')} />
      <TextField
        label={t('platform.audit.actionFilter')}
        hint={t('platform.audit.actionHint')}
        type="search"
        value={action}
        onChange={(e) => setAction(e.target.value)}
        className="max-w-sm [&_input]:font-mono"
      />
      {query.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {query.isPending ? <Skeleton className="h-64" /> : null}
      {query.isSuccess && items.length === 0 ? <p className="text-muted">{t('platform.audit.empty')}</p> : null}
      {items.length ? (
        <Table label={t('platform.audit.title')}>
          <thead>
            <tr>
              <th scope="col">{t('platform.audit.date')}</th>
              <th scope="col">{t('platform.audit.action')}</th>
              <th scope="col">{t('platform.audit.actor')}</th>
              <th scope="col">{t('platform.audit.school')}</th>
              <th scope="col">{t('platform.audit.details')}</th>
            </tr>
          </thead>
          <tbody>
            {items.map((x) => (
              <tr key={x.id} className="align-top">
                <td className="whitespace-nowrap">{formatDateTime(x.created_at)}</td>
                <td className="font-mono text-xs">{x.action}</td>
                <td>
                  {x.actor_email ?? t('platform.audit.system')}
                  {x.actor_role ? <div className="text-muted text-xs">{t(`roles.${x.actor_role}`)}</div> : null}
                </td>
                <td>{x.school_name ?? ''}</td>
                <td className="text-muted max-w-xs font-mono text-xs break-words">
                  {Object.keys(x.metadata).length ? JSON.stringify(x.metadata) : ''}
                </td>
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
