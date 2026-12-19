import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { BellOff, BellRing, CheckCheck } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { PageHeader, Section } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { SelectField } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { api, unwrap } from '@/lib/api'
import { cn } from '@/lib/cn'
import { errorMessage } from '@/lib/errors'
import { formatDateTime } from '@/lib/format'
import { disablePush, enablePush, isIos, pushState, type PushState } from '@/lib/push'
import { inAppPath, NOTIFICATIONS_KEY, type Notice, type Preferences } from './notifications'

const TIMES = Array.from({ length: 96 }, (_, i) => `${String(Math.floor(i / 4)).padStart(2, '0')}:${String((i % 4) * 15).padStart(2, '0')}`)

interface Page {
  items: Notice[]
  next_cursor: string | null
}

/** Notification centre and settings (§33). Reminders exist for learners only. */
export function NotificationsPage({ timeZone, learner }: { timeZone: string; learner: boolean }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const list = useInfiniteQuery({
    queryKey: [...NOTIFICATIONS_KEY, 'list'],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }): Promise<Page> =>
      unwrap(api.GET('/api/v1/notifications', { params: { query: { limit: 20, ...(pageParam ? { cursor: pageParam } : {}) } } })),
    getNextPageParam: (last) => last.next_cursor,
  })
  const refresh = () => queryClient.invalidateQueries({ queryKey: NOTIFICATIONS_KEY })
  const readAll = useMutation({ mutationFn: () => unwrap(api.POST('/api/v1/notifications/read-all')), onSuccess: refresh })
  const read = useMutation({
    mutationFn: (id: string) => unwrap(api.POST('/api/v1/notifications/{notification_id}/read', { params: { path: { notification_id: id } } })),
    onSuccess: refresh,
  })
  const items = list.data?.pages.flatMap((p) => p.items) ?? []
  const unread = items.some((n) => !n.read_at)

  async function open(notice: Notice) {
    if (!notice.read_at) await read.mutateAsync(notice.id).catch(() => undefined)
    const path = inAppPath(notice.url)
    if (path) await navigate({ to: path })
  }

  return (
    <div className="flex max-w-3xl flex-col gap-10">
      <PageHeader
        title={t('notifications.title')}
        description={t('notifications.description')}
        actions={
          <Button variant="secondary" disabled={!unread} loading={readAll.isPending} onClick={() => readAll.mutate()}>
            <CheckCheck /> {t('notifications.readAll')}
          </Button>
        }
      />
      <section aria-label={t('notifications.listLabel')} className="flex flex-col gap-3">
        {list.isPending ? <Skeleton className="h-40" /> : null}
        {list.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
        {list.isSuccess && items.length === 0 ? <p className="text-muted">{t('notifications.empty')}</p> : null}
        {items.length ? (
          <ul className="border-line divide-line divide-y rounded-[var(--radius-lg)] border">
            {items.map((n) => (
              <li key={n.id} className={cn('flex flex-wrap items-start gap-3 p-4', !n.read_at && 'bg-primary/5')}>
                <span aria-hidden="true" className={cn('mt-2 size-2 shrink-0 rounded-full', n.read_at ? 'bg-transparent' : 'bg-primary')} />
                <div className="flex min-w-48 flex-1 flex-col gap-1">
                  <p className="font-medium">
                    {n.title}
                    {n.read_at ? null : <span className="sr-only"> — {t('notifications.unread')}</span>}
                  </p>
                  <p className="text-muted text-sm">{n.body}</p>
                  <p className="text-muted text-xs">{formatDateTime(n.created_at, timeZone)}</p>
                </div>
                <div className="flex gap-2">
                  {n.url ? (
                    <Button size="sm" variant="secondary" onClick={() => void open(n)}>
                      {t('notifications.open')}
                    </Button>
                  ) : null}
                  {n.read_at ? null : (
                    <Button size="sm" variant="ghost" onClick={() => read.mutate(n.id)}>
                      {t('notifications.markRead')}
                    </Button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        ) : null}
        {list.hasNextPage ? (
          <div>
            <Button variant="secondary" loading={list.isFetchingNextPage} onClick={() => void list.fetchNextPage()}>
              {t('notifications.more')}
            </Button>
          </div>
        ) : null}
      </section>
      {learner ? <ReminderSettings /> : null}
      <PushSettings />
    </div>
  )
}

function ReminderSettings() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const prefs = useQuery({ queryKey: [...NOTIFICATIONS_KEY, 'preferences'], queryFn: () => unwrap(api.GET('/api/v1/notifications/preferences')) })
  const [draft, setDraft] = useState<Preferences | null>(null)
  if (prefs.data && draft === null) setDraft(prefs.data)
  const save = useMutation({
    mutationFn: (body: Preferences) =>
      unwrap(
        api.PUT('/api/v1/notifications/preferences', {
          body: { daily_reminder_enabled: body.daily_reminder_enabled, reminder_local_time: body.reminder_local_time, push_enabled: body.push_enabled },
        }),
      ),
    onSuccess: (data) => {
      queryClient.setQueryData([...NOTIFICATIONS_KEY, 'preferences'], data)
      setDraft(data)
    },
  })
  return (
    <Section title={t('notifications.remindersTitle')} description={t('notifications.remindersHelp', { zone: prefs.data?.timezone ?? 'Africa/Algiers' })}>
      {draft ? (
        <form
          className="border-line bg-surface flex flex-col gap-4 rounded-[var(--radius-lg)] border p-5"
          onSubmit={(event) => {
            event.preventDefault()
            save.mutate(draft)
          }}
        >
          <label className="flex min-h-11 items-center gap-3">
            <input type="checkbox" className="accent-[var(--color-primary)] size-5" checked={draft.daily_reminder_enabled} onChange={(e) => setDraft({ ...draft, daily_reminder_enabled: e.target.checked })} />
            {t('notifications.dailyReminder')}
          </label>
          <SelectField
            label={t('notifications.reminderTime')}
            value={draft.reminder_local_time}
            disabled={!draft.daily_reminder_enabled}
            onChange={(e) => setDraft({ ...draft, reminder_local_time: e.target.value })}
          >
            {TIMES.map((time) => (
              <option key={time} value={time}>
                {time}
              </option>
            ))}
          </SelectField>
          <label className="flex min-h-11 items-center gap-3">
            <input type="checkbox" className="accent-[var(--color-primary)] size-5" checked={draft.push_enabled} onChange={(e) => setDraft({ ...draft, push_enabled: e.target.checked })} />
            {t('notifications.pushChannel')}
          </label>
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" loading={save.isPending}>
              {t('common.save')}
            </Button>
            {save.isSuccess ? <span role="status" className="text-success text-sm">{t('notifications.saved')}</span> : null}
          </div>
          {save.isError ? <Alert tone="error">{errorMessage(save.error, t)}</Alert> : null}
        </form>
      ) : prefs.isError ? (
        <Alert tone="error">{t('common.loadError')}</Alert>
      ) : (
        <Skeleton className="h-40" />
      )}
    </Section>
  )
}

function PushSettings() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [state, setState] = useState<PushState | null>(null)
  useEffect(() => {
    void pushState().then(setState)
  }, [])
  const toggle = useMutation({
    mutationFn: async (on: boolean): Promise<PushState> => {
      if (on) return enablePush()
      await disablePush()
      return 'off'
    },
    onSuccess: (next) => {
      setState(next)
      void queryClient.invalidateQueries({ queryKey: [...NOTIFICATIONS_KEY, 'preferences'] })
    },
  })
  return (
    <Section title={t('notifications.deviceTitle')} description={t('notifications.deviceHelp')}>
      <div className="border-line bg-surface flex flex-col gap-3 rounded-[var(--radius-lg)] border p-5">
        {state === null ? <Skeleton className="h-11 w-48" /> : null}
        {state === 'on' ? (
          <>
            <p className="flex items-center gap-2 font-medium">
              <BellRing className="text-success size-5" aria-hidden="true" /> {t('notifications.pushOn')}
            </p>
            <div>
              <Button variant="secondary" loading={toggle.isPending} onClick={() => toggle.mutate(false)}>
                <BellOff /> {t('notifications.pushDisable')}
              </Button>
            </div>
          </>
        ) : null}
        {state === 'off' ? (
          <div>
            <Button loading={toggle.isPending} onClick={() => toggle.mutate(true)}>
              <BellRing /> {t('notifications.pushEnable')}
            </Button>
          </div>
        ) : null}
        {state === 'denied' ? <Alert>{t('notifications.pushDenied')}</Alert> : null}
        {state === 'needs-install' ? <Alert>{t('notifications.iosInstall')}</Alert> : null}
        {state === 'unsupported' ? <Alert>{isIos() ? t('notifications.iosOld') : t('notifications.pushUnsupported')}</Alert> : null}
        {toggle.isError ? <Alert tone="error">{errorMessage(toggle.error, t)}</Alert> : null}
        <p className="text-muted text-sm">{t('notifications.platforms')}</p>
      </div>
    </Section>
  )
}
