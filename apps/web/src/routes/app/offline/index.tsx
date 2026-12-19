import { useMutation } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { Check, CloudDownload, Layers, RefreshCw, Trash2, X } from 'lucide-react'
import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { PageHeader, Section } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button, buttonVariants } from '@/components/ui/button'
import { readableAnswer } from '@/features/learn/answer'
import { useMemoryLanguages } from '@/features/memory/memory'
import { isExpired, offlineQueue, useStoredPackages } from '@/features/offline/offline'
import { errorMessage } from '@/lib/errors'
import { formatDateTime } from '@/lib/format'
import { getMeta, offlineDb, type OutboxEvent, type StoredPackage } from '@/lib/offline/db'
import { useLive, useOnline } from '@/lib/offline/hooks'
import { downloadPackage, flush } from '@/lib/offline/sync'

export const Route = createFileRoute('/app/offline/')({ component: OfflinePage })

const REFRESH_AFTER_MS = 24 * 3600_000
const REASONS = new Set(['needs_connection', 'access_revoked', 'invalid_event', 'duplicate_event', 'resource_not_found', 'notion_suspended', 'invalid_answer'])

function OfflinePage() {
  const { t } = useTranslation()
  const online = useOnline()
  const { me } = Route.useRouteContext()
  const packages = useStoredPackages()
  const outbox = useLive((db) => db.outbox.orderBy('createdAt').reverse().toArray(), [], [] as OutboxEvent[])
  const lastSync = useLive(async (db) => (await getMeta(db, 'lastSyncAt')) as string | undefined, [], undefined)
  const pending = outbox.filter((e) => e.status === 'pending')
  const rejected = outbox.filter((e) => e.status === 'rejected')
  const graded = outbox.filter((e) => e.status === 'synced' && e.verdict)
  const { active } = useMemoryLanguages(undefined)
  const languages = online && active.length ? active.map((l) => ({ code: l.language_code, name: l.name_fr })) : packages.map((p) => ({ code: p.language, name: p.name }))
  const byCode = new Map(packages.map((p) => [p.language, p]))

  const sync = useMutation({
    mutationFn: async () => {
      const db = offlineDb()
      if (!db) throw new Error('no local store')
      return flush(db)
    },
  })
  const download = useMutation({
    mutationFn: async ({ code, name }: { code: string; name: string }) => {
      const db = offlineDb()
      if (!db) throw new Error('no local store')
      await downloadPackage(db, code, name)
    },
  })

  // A package older than a day is refreshed on its own when the app is online (§5).
  useEffect(() => {
    const db = offlineDb()
    if (!online || !db) return
    for (const p of packages) {
      if (Date.now() - Date.parse(p.savedAt) > REFRESH_AFTER_MS) void downloadPackage(db, p.language, p.name).catch(() => undefined)
    }
  }, [online, packages])

  return (
    <div className="flex max-w-4xl flex-col gap-10">
      <PageHeader title={t('offline.title')} description={t('offline.description')} />

      <Section title={t('offline.stateTitle')}>
        <div className="border-line bg-surface flex flex-wrap items-center gap-4 rounded-[var(--radius-lg)] border p-5">
          <div className="flex min-w-60 flex-1 flex-col gap-1">
            <p className="font-medium">{online ? t('offline.statusOnline') : t('offline.statusOffline')}</p>
            <p className="text-muted text-sm">
              {pending.length ? t('offline.pendingCount', { count: pending.length }) : t('offline.nothingPending')}
              {lastSync ? ` ${t('offline.lastSync', { date: formatDateTime(lastSync, me.timezone) })}` : ''}
            </p>
          </div>
          <Button variant="secondary" disabled={!online || !pending.length} loading={sync.isPending} onClick={() => sync.mutate()}>
            <RefreshCw /> {t('offline.syncNow')}
          </Button>
          {!online ? <p className="text-muted w-full text-sm">{t('offline.syncWhenBack')}</p> : null}
        </div>
        {sync.isSuccess ? (
          <Alert tone={sync.data.rejected ? 'error' : 'success'} className="mt-3">
            {t('offline.syncDone', { count: sync.data.sent })}
            {sync.data.rejected ? ` ${t('offline.syncRejected', { count: sync.data.rejected })}` : ''}
          </Alert>
        ) : null}
        {sync.isError ? <Alert tone="error" className="mt-3">{errorMessage(sync.error, t)}</Alert> : null}
      </Section>

      <Section title={t('offline.languagesTitle')} description={t('offline.languagesHelp')}>
        {languages.length === 0 ? <p className="text-muted">{online ? t('offline.noLanguage') : t('offline.noPackageOffline')}</p> : null}
        <ul className="grid gap-4 md:grid-cols-2">
          {languages.map((language) => (
            <LanguagePackage
              key={language.code}
              code={language.code}
              name={language.name}
              stored={byCode.get(language.code)}
              online={online}
              timeZone={me.timezone}
              downloading={download.isPending && download.variables.code === language.code}
              onDownload={() => download.mutate(language)}
            />
          ))}
        </ul>
        {download.isError ? <Alert tone="error" className="mt-3">{errorMessage(download.error, t)}</Alert> : null}
      </Section>

      {pending.length ? (
        <Section title={t('offline.pendingTitle')} description={t('offline.pendingHelp')}>
          <ul className="border-line divide-line divide-y rounded-[var(--radius-lg)] border">
            {pending.map((e) => (
              <li key={e.id} className="flex flex-wrap items-center justify-between gap-2 p-3 text-sm">
                <span lang={e.type === 'review' ? e.language : undefined}>{e.label}</span>
                <span className="text-muted">
                  {t(`offline.kind.${e.type}`)} · {formatDateTime(e.occurredAt, me.timezone)}
                </span>
              </li>
            ))}
          </ul>
        </Section>
      ) : null}

      {graded.length ? (
        <Section title={t('offline.gradedTitle')} description={t('offline.gradedHelp')}>
          <ul className="border-line divide-line divide-y rounded-[var(--radius-lg)] border">
            {graded.map((e) => (
              <li key={e.id} className="flex flex-col gap-1 p-3 text-sm">
                <span className="flex items-center gap-2 font-medium">
                  {e.verdict?.is_correct ? <Check className="text-success size-4" aria-hidden="true" /> : <X className="text-danger size-4" aria-hidden="true" />}
                  {e.label} — {e.verdict?.is_correct ? t('practice.right') : t('practice.wrong')}
                </span>
                {!e.verdict?.is_correct && e.verdict?.expected ? (
                  <span className="text-muted">
                    {t('practice.expected')}&nbsp;: {readableAnswer(e.exerciseType ?? '', e.verdict.expected)}
                  </span>
                ) : null}
              </li>
            ))}
          </ul>
        </Section>
      ) : null}

      {rejected.length ? (
        <Section title={t('offline.rejectedTitle')} description={t('offline.rejectedHelp')}>
          <ul className="border-line divide-line divide-y rounded-[var(--radius-lg)] border">
            {rejected.map((e) => (
              <li key={e.id} className="flex flex-wrap items-center justify-between gap-3 p-3 text-sm">
                <span className="flex flex-col">
                  <span>{e.label}</span>
                  <span className="text-muted">{t(`offline.reason.${REASONS.has(e.errorCode ?? '') ? e.errorCode : 'other'}`)}</span>
                </span>
                <Button variant="ghost" size="sm" onClick={() => void offlineDb()?.outbox.delete(e.id)}>
                  <Trash2 /> {t('offline.dismiss')}
                </Button>
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
    </div>
  )
}

function LanguagePackage({
  code,
  name,
  stored,
  online,
  timeZone,
  downloading,
  onDownload,
}: {
  code: string
  name: string
  stored: StoredPackage | undefined
  online: boolean
  timeZone: string
  downloading: boolean
  onDownload: () => void
}) {
  const { t } = useTranslation()
  const done = useLive((db) => db.done.where('language').equals(code).toArray(), [code], [])
  const queue = stored ? offlineQueue(stored.data, done) : []
  const exercises = stored ? stored.data.lessons.reduce((n, l) => n + l.exercises.length, 0) : 0
  return (
    <li className="border-line bg-surface flex flex-col gap-4 rounded-[var(--radius-lg)] border p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-display text-xl font-semibold">{name}</h3>
        {stored ? isExpired(stored) ? <Badge className="border-warning/60 bg-warning/15">{t('offline.expired')}</Badge> : <Badge>{t('offline.downloaded')}</Badge> : null}
      </div>
      {stored ? (
        <>
          <p className="text-muted text-sm">
            {t('offline.savedAt', { date: formatDateTime(stored.savedAt, timeZone) })} {t('offline.validUntil', { date: formatDateTime(stored.data.expires_at, timeZone) })}
          </p>
          <ul className="text-sm">
            <li>{t('offline.cardsToday', { count: queue.length })}</li>
            <li>{t('offline.lessonsCount', { count: stored.data.lessons.length })}</li>
            <li>{t('offline.exercisesCount', { count: exercises })}</li>
          </ul>
          <div className="flex flex-wrap gap-2">
            {queue.length ? (
              <Link to="/app/offline/review" search={{ lang: code }} className={buttonVariants()}>
                <Layers /> {t('offline.review')}
              </Link>
            ) : (
              <p className="text-muted text-sm">{t('offline.nothingToReview')}</p>
            )}
          </div>
          {stored.data.lessons.length ? (
            <div className="flex flex-col gap-2">
              <h4 className="text-sm font-medium">{t('offline.lessonsTitle')}</h4>
              <ul className="flex flex-col gap-1">
                {stored.data.lessons.map((lesson) => (
                  <li key={lesson.id}>
                    <Link to="/app/offline/lessons/$lessonId" params={{ lessonId: lesson.id }} search={{ lang: code }} className="text-primary text-sm underline-offset-4 hover:underline">
                      {lesson.title}
                    </Link>
                    <span className="text-muted text-xs"> · {lesson.course_title}</span>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </>
      ) : (
        <p className="text-muted text-sm">{t('offline.notDownloaded')}</p>
      )}
      <div className="mt-auto">
        <Button variant="secondary" disabled={!online} loading={downloading} onClick={onDownload}>
          <CloudDownload /> {stored ? t('offline.update') : t('offline.download')}
        </Button>
        {!online ? <p className="text-muted mt-1 text-xs">{t('offline.needsConnection')}</p> : null}
      </div>
    </li>
  )
}
