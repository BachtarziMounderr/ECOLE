import { Link } from '@tanstack/react-router'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import type { components } from '@lingua/api-client'
import { Alert } from '@/components/ui/alert'
import { LevelBadge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/skeleton'
import { Panel, PanelTitle, ShareBar } from '@/features/dashboard/hero'
import { AlertTag, ClassLink, StudentLink, useFollowDashboard, type Space } from '@/features/follow/follow'
import { formatNumber } from '@/lib/format'

type Dashboard = components['schemas']['FollowDashboardOut']

const pct = (v: number | null | undefined) => (v === null || v === undefined ? '–' : `${Math.round(v)}\u00a0%`)

/** Rows of a dashboard table (maquettes): hairlines between rows, none under the last one. */
const TABLE =
  'w-full min-w-[36rem] border-separate border-spacing-0 text-start [&_td]:border-line [&_td]:border-b [&_td]:py-3.5 [&_td]:pe-3 [&_th]:border-line [&_th]:border-b [&_th]:pe-3 [&_th]:text-start [&_tbody_tr:last-child_td]:border-b-0 [&_tbody_tr:last-child_th]:border-b-0 [&_thead_th]:pb-3 [&_thead_th]:text-sm [&_thead_th]:font-semibold [&_thead_th]:text-muted'

/** Focusable so a table wider than the screen scrolls from the keyboard (WCAG 2.1.1). */
function Scroll({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div role="region" aria-label={label} tabIndex={0} className="-mx-1 overflow-x-auto px-1">
      {children}
    </div>
  )
}

/**
 * "Suivi des élèves" block of a staff home (§30): the same data as the follow pages, read once.
 * `children` renders the panels from the loaded data.
 */
export function FollowBlock({ space, children }: { space: Space; children: (data: Dashboard) => ReactNode }) {
  const { t } = useTranslation()
  const follow = useFollowDashboard(space)
  return (
    <section aria-labelledby="follow-title" className="flex flex-col gap-5 pt-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h2 id="follow-title" className="font-display text-[2rem] leading-tight font-semibold tracking-[-0.02em]">
            {t('follow.title')}
          </h2>
          <p className="text-muted">{t(space === 'teach' ? 'follow.descriptionTeacher' : 'follow.descriptionSchool')}</p>
        </div>
        <Link
          to={space === 'teach' ? '/teach/follow' : '/school/follow'}
          className="text-primary border-line-strong inline-flex h-11 items-center rounded-full border-[1.5px] px-5 font-semibold hover:bg-sunken"
        >
          {t('follow.open')}
        </Link>
      </div>
      {follow.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {follow.isPending ? <Skeleton className="h-64 rounded-[var(--radius-lg)]" /> : null}
      {follow.data ? children(follow.data) : null}
    </section>
  )
}

/** Students to support: below the pass mark or inactive (follow alerts). */
export function AlertsPanel({ space, data, limit = 6, className }: { space: Space; data: Dashboard; limit?: number; className?: string }) {
  const { t } = useTranslation()
  const rows = data.alerts.slice(0, limit)
  return (
    <Panel aria-labelledby="alerts-title" delay={0.35} className={className}>
      <div className="flex flex-col gap-1">
        <PanelTitle id="alerts-title">{t('follow.alerts.title')}</PanelTitle>
        <p className="text-muted">{t('follow.alerts.description')}</p>
      </div>
      {rows.length ? (
        <Scroll label={t('follow.alerts.title')}>
          <table className={TABLE}>
            <thead>
              <tr>
                <th scope="col">{t('follow.alerts.student')}</th>
                <th scope="col">{t('follow.classes.class')}</th>
                <th scope="col">{t('follow.alerts.reason')}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((a) => (
                <tr key={`${a.class_id}-${a.student_id}`}>
                  <th scope="row" className="font-semibold">
                    <StudentLink space={space} classId={a.class_id} studentId={a.student_id}>
                      {a.first_name} {a.last_name}
                    </StudentLink>
                  </th>
                  <td>{a.class_name}</td>
                  <td>
                    <AlertTag type={a.type} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Scroll>
      ) : (
        <p className="text-muted">{t('follow.alerts.none')}</p>
      )}
      {data.alerts.length > rows.length ? (
        <Link to={space === 'teach' ? '/teach/follow' : '/school/follow'} className="text-primary w-fit font-semibold underline-offset-4 hover:underline">
          {t('follow.alerts.all', { count: data.alerts.length })}
        </Link>
      ) : null}
    </Panel>
  )
}

/** Notions with the highest failure rate, as bars (rates are 0–100). */
export function DifficultNotionsPanel({ data, className }: { data: Dashboard; className?: string }) {
  const { t } = useTranslation()
  const rows = data.difficult_notions.slice(0, 5)
  return (
    <Panel aria-labelledby="notions-title" delay={0.4} className={className}>
      <div className="flex flex-col gap-1">
        <PanelTitle id="notions-title">{t('follow.notions.difficult')}</PanelTitle>
        <p className="text-muted">{t('follow.notions.difficultHelp')}</p>
      </div>
      {rows.length ? (
        <ul className="flex flex-col gap-4">
          {rows.map((n) => (
            <li key={n.notion_id} className="flex flex-col gap-2">
              <span className="flex justify-between gap-3">
                <span className="font-semibold">{n.front}</span>
                <span className="text-muted tabular-nums">{t('dashboard.teacher.failure', { value: pct(n.failure_rate) })}</span>
              </span>
              <ShareBar value={(n.failure_rate ?? 0) / 100} />
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-muted">{t('follow.notions.none')}</p>
      )}
    </Panel>
  )
}

/** Every class with its size, 30-day average and weekly activity (school administration). */
export function ClassesPanel({ space, data, className }: { space: Space; data: Dashboard; className?: string }) {
  const { t } = useTranslation()
  return (
    <Panel aria-labelledby="classes-follow-title" delay={0.3} className={className}>
      <PanelTitle id="classes-follow-title">{t('follow.classes.title')}</PanelTitle>
      {data.classes.length ? (
        <Scroll label={t('follow.classes.title')}>
          <table className={TABLE}>
            <thead>
              <tr>
                <th scope="col">{t('follow.classes.class')}</th>
                <th scope="col">{t('follow.classes.students')}</th>
                <th scope="col">{t('follow.classes.avg')}</th>
                <th scope="col" className="w-[28%]">
                  {t('follow.classes.active')}
                </th>
                <th scope="col">{t('follow.classes.lessons')}</th>
              </tr>
            </thead>
            <tbody>
              {data.classes.map((c) => (
                <tr key={c.id}>
                  <th scope="row" className="font-semibold">
                    <span className="flex flex-wrap items-center gap-2">
                      <ClassLink space={space} classId={c.id}>
                        {c.name}
                      </ClassLink>
                      <LevelBadge level={c.cefr_level} />
                    </span>
                  </th>
                  <td className="tabular-nums">{formatNumber(c.students)}</td>
                  <td className="tabular-nums">{pct(c.avg_score_30d)}</td>
                  <td>
                    <span className="flex items-center gap-3">
                      <ShareBar value={c.students ? c.active_students_7d / c.students : 0} className="flex-1" />
                      <span className="tabular-nums whitespace-nowrap">{t('follow.classes.activeOf', { active: c.active_students_7d, total: c.students })}</span>
                    </span>
                  </td>
                  <td className="tabular-nums">{c.lessons_needing_attention ? t('follow.classes.attention', { count: c.lessons_needing_attention }) : '–'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Scroll>
      ) : (
        <p className="text-muted">{t('follow.classes.none')}</p>
      )}
    </Panel>
  )
}
