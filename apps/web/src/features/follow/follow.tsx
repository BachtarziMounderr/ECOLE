import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import type { components } from '@lingua/api-client'
import { AlertTriangle, ArrowLeft, Moon } from 'lucide-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Figure, PageHeader, Section, Table } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { LevelBadge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/skeleton'
import { WeeklyCounts, WeeklyScores } from '@/features/progress/weekly-chart'
import { api, unwrap } from '@/lib/api'
import { formatDate, formatNumber } from '@/lib/format'

/** Who is looking: a teacher (own classes) or the school's administration (every class). The
 * server enforces it; the space only picks the endpoints and the links. */
export type Space = 'teach' | 'school'

type Dashboard = components['schemas']['FollowDashboardOut']
type ClassFollow = components['schemas']['ClassFollowOut']
type StudentFollow = components['schemas']['StudentFollowOut']
type NotionRow = components['schemas']['NotionRow']
type StudentRow = components['schemas']['StudentRow']
type AIFullMark = components['schemas']['AIFullMark']

const pct = (v: number | null | undefined) => (v === null || v === undefined ? '–' : `${Math.round(v)} %`)

export const FOLLOW_KEY = ['follow'] as const

export function useFollowDashboard(space: Space) {
  return useQuery({
    queryKey: [...FOLLOW_KEY, space, 'dashboard'],
    queryFn: () => (space === 'teach' ? unwrap(api.GET('/api/v1/teach/dashboard')) : unwrap(api.GET('/api/v1/school/follow'))),
  })
}

// --- links ---------------------------------------------------------------------------------

const linkClass = 'text-primary font-medium underline-offset-4 hover:underline'

export function ClassLink({ space, classId, children, className }: { space: Space; classId: string; children: ReactNode; className?: string }) {
  return space === 'teach' ? (
    <Link to="/teach/follow/$classId" params={{ classId }} className={className ?? linkClass}>
      {children}
    </Link>
  ) : (
    <Link to="/school/follow/$classId" params={{ classId }} className={className ?? linkClass}>
      {children}
    </Link>
  )
}

export function StudentLink({ space, classId, studentId, children }: { space: Space; classId: string; studentId: string; children: ReactNode }) {
  return space === 'teach' ? (
    <Link to="/teach/follow/$classId/$studentId" params={{ classId, studentId }} className={linkClass}>
      {children}
    </Link>
  ) : (
    <Link to="/school/follow/$classId/$studentId" params={{ classId, studentId }} className={linkClass}>
      {children}
    </Link>
  )
}

function BackLink({ space, classId, label }: { space: Space; classId?: string; label: string }) {
  const cls = 'text-primary inline-flex items-center gap-1 text-sm font-medium underline-offset-4 hover:underline'
  const body = (
    <>
      <ArrowLeft aria-hidden="true" className="size-4" /> {label}
    </>
  )
  if (classId) return <ClassLink space={space} classId={classId} className={cls}>{body}</ClassLink>
  return space === 'teach' ? (
    <Link to="/teach/follow" className={cls}>
      {body}
    </Link>
  ) : (
    <Link to="/school/follow" className={cls}>
      {body}
    </Link>
  )
}

export function AlertTag({ type }: { type: string | null | undefined }) {
  const { t } = useTranslation()
  if (!type) return null
  const Icon = type === 'inactive' ? Moon : AlertTriangle
  return (
    <span className="border-warning/50 bg-warning/10 inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium">
      <Icon aria-hidden="true" className="size-3.5" />
      {t(`follow.alert.${type === 'inactive' ? 'inactive' : 'low_score'}`)}
    </span>
  )
}

// --- dashboard (§30: classes at a glance, students to watch) -----------------------------------

/** The follow-up summary: one row per class, then the students who need attention. */
export function FollowSummary({ space, data, compact = false }: { space: Space; data: Dashboard; compact?: boolean }) {
  const { t } = useTranslation()
  const alerts = compact ? data.alerts.slice(0, 6) : data.alerts
  return (
    <div className="flex flex-col gap-8">
      {data.classes.length ? (
        <Table label={t('follow.classes.title')}>
          <thead>
            <tr>
              <th scope="col">{t('follow.classes.class')}</th>
              <th scope="col">{t('follow.classes.students')}</th>
              <th scope="col">{t('follow.classes.avg')}</th>
              <th scope="col">{t('follow.classes.active')}</th>
              <th scope="col">{t('follow.classes.lessons')}</th>
            </tr>
          </thead>
          <tbody>
            {data.classes.map((c) => (
              <tr key={c.id}>
                <td>
                  <span className="flex flex-wrap items-center gap-2">
                    <ClassLink space={space} classId={c.id}>
                      {c.name}
                    </ClassLink>
                    <LevelBadge level={c.cefr_level} />
                  </span>
                </td>
                <td className="tabular-nums">{formatNumber(c.students)}</td>
                <td className="tabular-nums">{pct(c.avg_score_30d)}</td>
                <td className="tabular-nums">{t('follow.classes.activeOf', { active: c.active_students_7d, total: c.students })}</td>
                <td className="tabular-nums">{c.lessons_needing_attention ? t('follow.classes.attention', { count: c.lessons_needing_attention }) : '–'}</td>
              </tr>
            ))}
          </tbody>
        </Table>
      ) : (
        <p className="border-line-strong text-muted rounded-[var(--radius-lg)] border border-dashed p-6">{t('follow.classes.none')}</p>
      )}
      <Section title={t('follow.alerts.title')} description={t('follow.alerts.description')}>
        {alerts.length ? (
          <ul className="border-line bg-surface divide-line divide-y rounded-[var(--radius-lg)] border">
            {alerts.map((a) => (
              <li key={`${a.class_id}-${a.student_id}`} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
                <span className="flex flex-col">
                  <StudentLink space={space} classId={a.class_id} studentId={a.student_id}>
                    {a.first_name} {a.last_name}
                  </StudentLink>
                  <span className="text-muted text-sm">{a.class_name}</span>
                </span>
                <AlertTag type={a.type} />
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted">{t('follow.alerts.none')}</p>
        )}
        {compact && data.alerts.length > alerts.length ? (
          <BackLink space={space} label={t('follow.alerts.all', { count: data.alerts.length })} />
        ) : null}
      </Section>
      {!compact ? (
        <Section title={t('follow.notions.difficult')} description={t('follow.notions.difficultHelp')}>
          <NotionTable rows={data.difficult_notions} metric="failure" />
        </Section>
      ) : null}
    </div>
  )
}

export function FollowDashboardPage({ space }: { space: Space }) {
  const { t } = useTranslation()
  const data = useFollowDashboard(space)
  return (
    <div className="flex max-w-6xl flex-col gap-8">
      <PageHeader title={t('follow.title')} description={t(space === 'teach' ? 'follow.descriptionTeacher' : 'follow.descriptionSchool')} />
      {data.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {data.isPending ? <Skeleton className="h-64" /> : null}
      {data.data ? <FollowSummary space={space} data={data.data} /> : null}
    </div>
  )
}

// --- notions ------------------------------------------------------------------------------

function NotionTable({ rows, metric }: { rows: NotionRow[]; metric: 'errors' | 'failure' | 'review' }) {
  const { t } = useTranslation()
  if (!rows.length) return <p className="text-muted text-sm">{t('follow.notions.none')}</p>
  return (
    <Table label={t(`follow.notions.${metric === 'errors' ? 'errors' : metric === 'failure' ? 'difficult' : 'toReview'}`)}>
      <thead>
        <tr>
          <th scope="col">{t('follow.notions.notion')}</th>
          {metric === 'errors' ? <th scope="col">{t('follow.notions.occurrences')}</th> : null}
          {metric === 'failure' ? <th scope="col">{t('follow.notions.failureRate')}</th> : null}
          {metric === 'review' ? <th scope="col">{t('follow.notions.lapses')}</th> : null}
          <th scope="col">{t('follow.notions.students')}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((n) => (
          <tr key={n.notion_id}>
            <td>
              <span className="flex flex-wrap items-center gap-2">
                {n.front}
                {n.majority ? <span className="bg-warning/15 rounded-full px-2 py-0.5 text-xs font-medium">{t('follow.notions.majority')}</span> : null}
              </span>
            </td>
            {metric === 'errors' ? <td className="tabular-nums">{formatNumber(n.occurrences ?? 0)}</td> : null}
            {metric === 'failure' ? <td className="tabular-nums">{pct(n.failure_rate)}</td> : null}
            {metric === 'review' ? <td className="tabular-nums">{formatNumber(n.lapses ?? 0)}</td> : null}
            <td className="tabular-nums">{formatNumber(n.students ?? 0)}</td>
          </tr>
        ))}
      </tbody>
    </Table>
  )
}

// --- class --------------------------------------------------------------------------------

export function ClassFollowPage({ space, classId }: { space: Space; classId: string }) {
  const { t } = useTranslation()
  const data = useQuery({
    queryKey: [...FOLLOW_KEY, space, 'class', classId],
    queryFn: () =>
      space === 'teach'
        ? unwrap(api.GET('/api/v1/teach/classes/{class_id}/follow', { params: { path: { class_id: classId } } }))
        : unwrap(api.GET('/api/v1/school/classes/{class_id}/follow', { params: { path: { class_id: classId } } })),
  })
  return (
    <div className="flex max-w-6xl flex-col gap-8">
      <BackLink space={space} label={t('follow.back')} />
      {data.isError ? <Alert tone="error">{t('follow.notFound')}</Alert> : null}
      {data.isPending ? <Skeleton className="h-64" /> : null}
      {data.data ? <ClassFollowView space={space} data={data.data} /> : null}
    </div>
  )
}

function ClassFollowView({ space, data }: { space: Space; data: ClassFollow }) {
  const { t } = useTranslation()
  const weeks = data.activity.map((w) => w.week)
  const lastWeek = data.activity[data.activity.length - 1]
  const scored = data.students.map((s) => s.avg_score).filter((v): v is number => v !== null && v !== undefined)
  const avg = scored.length ? scored.reduce((a, b) => a + b, 0) / scored.length : null
  const alerts = data.students.filter((s) => s.alert).length
  return (
    <>
      <PageHeader
        title={data.name}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <LevelBadge level={data.cefr_level} /> {t('follow.class.lead')}
          </span>
        }
      />
      <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Figure label={t('follow.class.students')} value={formatNumber(data.students.length)} />
        <Figure label={t('follow.class.avg')} value={pct(avg)} hint={t('follow.class.avgHint')} />
        <Figure label={t('follow.class.activeWeek')} value={formatNumber(lastWeek?.active_students ?? 0)} hint={t('follow.class.activeWeekHint')} />
        <Figure label={t('follow.class.alerts')} value={formatNumber(alerts)} hint={t('follow.class.alertsHint')} />
      </dl>

      <Section title={t('follow.students.title')} description={t('follow.students.description')}>
        {data.students.length ? <StudentsTable space={space} classId={data.class_id} rows={data.students} /> : <p className="text-muted">{t('follow.students.none')}</p>}
      </Section>

      <div className="grid gap-8 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Section title={t('follow.activity.title')} description={t('follow.activity.description')}>
          <div className="border-line bg-surface rounded-[var(--radius-lg)] border p-4 sm:p-5">
            <WeeklyScores title={t('follow.activity.scores')} weeks={weeks} series={[{ label: t('follow.activity.avg'), values: data.activity.map((w) => w.avg_score), slot: 1 }]} />
          </div>
        </Section>
        <Section title={t('follow.activity.exercises')} description={t('follow.activity.exercisesHelp')}>
          <div className="border-line bg-surface rounded-[var(--radius-lg)] border p-4 sm:p-5">
            <WeeklyCounts
              weeks={weeks}
              values={data.activity.map((w) => w.exercises)}
              label={t('follow.activity.exercises')}
              bar={(count, date) => t('follow.activity.exercisesBar', { count, date })}
            />
          </div>
        </Section>
      </div>

      <Section title={t('follow.lessons.title')} description={t('follow.lessons.description')}>
        {data.lessons.length ? (
          <Table label={t('follow.lessons.title')}>
            <thead>
              <tr>
                <th scope="col">{t('follow.lessons.lesson')}</th>
                <th scope="col">{t('follow.lessons.attempted')}</th>
                <th scope="col">{t('follow.lessons.validated')}</th>
                <th scope="col">{t('follow.lessons.avg')}</th>
              </tr>
            </thead>
            <tbody>
              {data.lessons.map((l) => (
                <tr key={l.lesson_id}>
                  <td>
                    <span className="flex flex-col">
                      <span className="font-medium">{l.title}</span>
                      <span className="text-muted text-xs">{l.course_title}</span>
                    </span>
                  </td>
                  <td className="tabular-nums">{t('follow.lessons.of', { count: l.students_attempted, total: data.students.length })}</td>
                  <td className="tabular-nums">{pct(l.validated_pct)}</td>
                  <td className="tabular-nums">{pct(l.avg_score)}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        ) : (
          <p className="text-muted">{t('follow.lessons.none')}</p>
        )}
      </Section>

      <div className="grid gap-8 lg:grid-cols-3">
        <Section title={t('follow.notions.errors')} description={t('follow.notions.errorsHelp')}>
          <NotionTable rows={data.frequent_errors} metric="errors" />
        </Section>
        <Section title={t('follow.notions.difficult')} description={t('follow.notions.difficultHelp')}>
          <NotionTable rows={data.difficult_notions} metric="failure" />
        </Section>
        <Section title={t('follow.notions.toReview')} description={t('follow.notions.toReviewHelp')}>
          <NotionTable rows={data.notions_to_review} metric="review" />
        </Section>
      </div>
      <AIFullMarks marks={data.ai_full_marks ?? []} />
      <p className="text-muted text-sm">{t('follow.scope')}</p>
    </>
  )
}

function StudentsTable({ space, classId, rows }: { space: Space; classId: string; rows: StudentRow[] }) {
  const { t } = useTranslation()
  return (
    <Table label={t('follow.students.title')}>
      <thead>
        <tr>
          <th scope="col">{t('follow.students.name')}</th>
          <th scope="col">{t('follow.students.level')}</th>
          <th scope="col">{t('follow.students.lessons')}</th>
          <th scope="col">{t('follow.students.avg')}</th>
          <th scope="col">{t('follow.students.last')}</th>
          <th scope="col">{t('follow.students.reviews')}</th>
          <th scope="col">{t('follow.students.regularity')}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((s) => (
          <tr key={s.id}>
            <td>
              <span className="flex flex-wrap items-center gap-2">
                <StudentLink space={space} classId={classId} studentId={s.id}>
                  {s.first_name} {s.last_name}
                </StudentLink>
                <AlertTag type={s.alert} />
              </span>
            </td>
            <td>{s.level ? <LevelBadge level={s.level} /> : '–'}</td>
            <td className="tabular-nums">{t('follow.students.lessonsOf', { validated: s.lessons_validated, attempted: s.lessons_attempted })}</td>
            <td className="tabular-nums">{pct(s.avg_score)}</td>
            <td className="tabular-nums">{s.last_activity_at ? formatDate(s.last_activity_at) : t('follow.students.never')}</td>
            <td className="tabular-nums">{formatNumber(s.due_reviews)}</td>
            <td className="tabular-nums">{pct(s.review_regularity_pct)}</td>
          </tr>
        ))}
      </tbody>
    </Table>
  )
}

// --- student ------------------------------------------------------------------------------

export function StudentFollowPage({ space, classId, studentId }: { space: Space; classId: string; studentId: string }) {
  const { t } = useTranslation()
  const data = useQuery({
    queryKey: [...FOLLOW_KEY, space, 'student', classId, studentId],
    queryFn: () => {
      const params = { params: { path: { class_id: classId, student_id: studentId } } }
      return space === 'teach'
        ? unwrap(api.GET('/api/v1/teach/classes/{class_id}/students/{student_id}/follow', params))
        : unwrap(api.GET('/api/v1/school/classes/{class_id}/students/{student_id}/follow', params))
    },
  })
  return (
    <div className="flex max-w-6xl flex-col gap-8">
      <BackLink space={space} classId={classId} label={data.data ? t('follow.backTo', { name: data.data.class_name }) : t('follow.backClass')} />
      {data.isError ? <Alert tone="error">{t('follow.notFound')}</Alert> : null}
      {data.isPending ? <Skeleton className="h-64" /> : null}
      {data.data ? <StudentFollowView data={data.data} /> : null}
    </div>
  )
}

function StudentFollowView({ data }: { data: StudentFollow }) {
  const { t, i18n } = useTranslation()
  const s = data.student
  return (
    <>
      <PageHeader
        title={`${s.first_name} ${s.last_name}`}
        description={
          <span className="flex flex-wrap items-center gap-2">
            {data.class_name}
            {s.level ? <LevelBadge level={s.level} /> : null}
            <AlertTag type={s.alert} />
          </span>
        }
      />
      <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Figure label={t('follow.student.lessons')} value={t('follow.students.lessonsOf', { validated: s.lessons_validated, attempted: s.lessons_attempted })} />
        <Figure label={t('follow.student.avg')} value={pct(s.avg_score)} />
        <Figure label={t('follow.student.reviews')} value={formatNumber(s.due_reviews)} hint={t('follow.student.reviewsHint', { count: s.reviews_done_30d })} />
        <Figure
          label={t('follow.student.last')}
          value={s.last_activity_at ? formatDate(s.last_activity_at) : t('follow.students.never')}
          hint={t('follow.student.regularity', { value: pct(s.review_regularity_pct) })}
        />
      </dl>

      <Section title={t('follow.student.lessonsTitle')}>
        {data.lessons.length ? (
          <Table label={t('follow.student.lessonsTitle')}>
            <thead>
              <tr>
                <th scope="col">{t('follow.lessons.lesson')}</th>
                <th scope="col">{t('follow.student.status')}</th>
                <th scope="col">{t('follow.student.best')}</th>
                <th scope="col">{t('follow.student.lastScore')}</th>
                <th scope="col">{t('follow.student.attempts')}</th>
              </tr>
            </thead>
            <tbody>
              {data.lessons.map((l) => (
                <tr key={l.lesson_id}>
                  <td>
                    <span className="flex flex-col">
                      <span className="font-medium">{l.title}</span>
                      <span className="text-muted text-xs">{l.course_title}</span>
                    </span>
                  </td>
                  <td>{t(`follow.lessonStatus.${l.status ?? 'not_started'}`)}</td>
                  <td className="tabular-nums">{pct(l.best_score)}</td>
                  <td className="tabular-nums">{pct(l.last_score)}</td>
                  <td className="tabular-nums">{formatNumber(l.attempts)}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        ) : (
          <p className="text-muted">{t('follow.lessons.none')}</p>
        )}
      </Section>

      <Section title={t('follow.student.timeline')} description={t('follow.student.timelineHelp')}>
        {data.timeline.length ? (
          <Table label={t('follow.student.timeline')}>
            <thead>
              <tr>
                <th scope="col">{t('follow.student.date')}</th>
                <th scope="col">{t('follow.lessons.lesson')}</th>
                <th scope="col">{t('follow.student.score')}</th>
              </tr>
            </thead>
            <tbody>
              {data.timeline.map((p) => (
                <tr key={`${p.at}-${p.lesson_title}`}>
                  <td className="tabular-nums">{formatDate(p.at)}</td>
                  <td>{p.lesson_title}</td>
                  <td className="tabular-nums">
                    {pct(p.score)} {p.passed ? <span className="text-success">{t('progress.results.passed')}</span> : <span className="text-muted">{t('progress.results.failed')}</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </Table>
        ) : (
          <p className="text-muted">{t('follow.student.noTimeline')}</p>
        )}
      </Section>

      <div className="grid gap-8 lg:grid-cols-2">
        <Section title={t('follow.notions.errors')} description={t('follow.student.errorsHelp')}>
          <NotionTable rows={data.frequent_errors} metric="errors" />
        </Section>
        <Section title={t('follow.notions.toReview')}>
          {data.notions_to_review.length ? (
            <Table label={t('follow.notions.toReview')}>
              <thead>
                <tr>
                  <th scope="col">{t('follow.notions.notion')}</th>
                  <th scope="col">{t('follow.student.status')}</th>
                  <th scope="col">{t('follow.notions.lapses')}</th>
                </tr>
              </thead>
              <tbody>
                {data.notions_to_review.map((n) => (
                  <tr key={n.front}>
                    <td>{n.front}</td>
                    <td>{t(`follow.notionStatus.${n.status}`)}</td>
                    <td className="tabular-nums">{formatNumber(n.lapses)}</td>
                  </tr>
                ))}
              </tbody>
            </Table>
          ) : (
            <p className="text-muted text-sm">{t('follow.notions.none')}</p>
          )}
        </Section>
      </div>

      <Section title={t('follow.student.levels')}>
        {data.level_history.length ? (
          <ul className="border-line bg-surface divide-line divide-y rounded-[var(--radius-lg)] border">
            {data.level_history.map((e) => (
              <li key={`${e.kind}-${e.occurred_at}`} className="flex flex-wrap items-center gap-3 px-5 py-3 text-sm">
                <LevelBadge level={e.from_level} />
                <span aria-hidden="true">→</span>
                <LevelBadge level={e.to_level} />
                <span className="text-muted">
                  {e.kind === 'change'
                    ? t('follow.level.change')
                    : t('follow.level.proposal', { status: t(`follow.level.status.${e.status ?? 'pending'}`) })}
                  , {formatDate(e.occurred_at)}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted">{t('follow.student.noLevels')}</p>
        )}
      </Section>

      <Section title={t('follow.student.history')}>
        {data.history.length ? (
          <ul className="border-line bg-surface divide-line divide-y rounded-[var(--radius-lg)] border">
            {data.history.map((h) => (
              <li key={`${h.type}-${h.at}-${h.title}`} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-sm">
                <span>
                  {h.type === 'reviews'
                    ? t('follow.history.reviews', { count: Number(h.title) })
                    : t(`follow.history.${h.type === 'lesson_validated' ? 'lesson_validated' : h.type === 'level' ? 'level' : 'assessment'}`, { title: h.title })}
                </span>
                <span className="text-muted flex items-center gap-3 tabular-nums">
                  {h.score !== null && h.score !== undefined ? <span className="text-fg font-semibold">{pct(h.score)}</span> : null}
                  {new Date(h.at).toLocaleDateString(i18n.language, { day: 'numeric', month: 'short', year: 'numeric' })}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted">{t('follow.student.noHistory')}</p>
        )}
      </Section>
      <p className="text-muted text-sm">{t('follow.scope')}</p>
    </>
  )
}

/** KI-022 (DEC-079): free answers the AI gave full marks, for the teacher to re-read. */
function AIFullMarks({ marks }: { marks: AIFullMark[] }) {
  const { t } = useTranslation()
  return (
    <Section title={t('follow.aiFullMarks.title')} description={t('follow.aiFullMarks.description')}>
      {marks.length ? (
        <ul className="flex flex-col gap-3">
          {marks.map((m) => (
            <li key={m.attempt_id} className="border-line bg-surface flex flex-col gap-2 rounded-[var(--radius-md)] border p-4">
              <p className="text-sm">
                <span className="font-semibold">{m.student_name}</span>
                <span className="text-muted">
                  {' · '}
                  {m.lesson_title} · {m.in_assessment ? t('follow.aiFullMarks.assessment') : t('follow.aiFullMarks.practice')} ·{' '}
                  {formatDate(m.answered_at)}
                </span>
              </p>
              {m.question ? <p className="text-muted text-sm">{m.question}</p> : null}
              <blockquote className="border-primary/40 border-s-4 ps-3 whitespace-pre-wrap">{m.answer}</blockquote>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-muted">{t('follow.aiFullMarks.none')}</p>
      )}
    </Section>
  )
}
