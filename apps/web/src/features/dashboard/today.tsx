import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { AlertTriangle, BookOpen, Layers, MessagesSquare } from 'lucide-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import type { components } from '@lingua/api-client'
import { Section } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { LevelBadge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/skeleton'
import { api, unwrap } from '@/lib/api'

type DashboardLanguage = components['schemas']['DashboardLanguage']

export const DASHBOARD_KEY = ['progress', 'dashboard'] as const

/**
 * REQ-GEN-007 / §45: for each language, what to learn, what may be forgotten, what to review
 * today and how to use it, each one click from the page that does it.
 */
export function TodayPlan() {
  const { t } = useTranslation()
  const dashboard = useQuery({ queryKey: DASHBOARD_KEY, queryFn: () => unwrap(api.GET('/api/v1/progress/dashboard')) })
  if (dashboard.isPending) return <Skeleton className="h-48" />
  if (dashboard.isError) return <Alert tone="error">{t('common.loadError')}</Alert>
  if (!dashboard.data.languages.length) return null
  return (
    <Section title={t('dashboard.today.title')} description={t('dashboard.today.description')}>
      <div className="flex flex-col gap-6">
        {dashboard.data.languages.map((l) => (
          <LanguagePlan key={l.language_code} plan={l} />
        ))}
      </div>
    </Section>
  )
}

function LanguagePlan({ plan }: { plan: DashboardLanguage }) {
  const { t } = useTranslation()
  const lang = plan.language_code
  const toReview = plan.due_today + plan.new_today
  const lesson = plan.next_lesson
  const rec = plan.recommendation
  return (
    <section aria-labelledby={`plan-${lang}`} className="flex flex-col gap-3">
      <h3 id={`plan-${lang}`} className="flex items-center gap-2 font-semibold">
        {plan.name_fr} {plan.level ? <LevelBadge level={plan.level} /> : null}
      </h3>
      <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Step
          icon={<BookOpen aria-hidden="true" className="size-5" />}
          label={t('dashboard.today.learn')}
          to={lesson ? '/app/learn/lessons/$lessonId' : '/app/learn'}
          params={lesson ? { lessonId: lesson.lesson_id } : undefined}
          value={lesson ? lesson.title : t('dashboard.today.noLesson')}
          detail={
            lesson
              ? `${t(`dashboard.today.lessonState.${lesson.status}`)} · ${lesson.course_title}`
              : t('dashboard.today.noLessonHint')
          }
        />
        <Step
          icon={<AlertTriangle aria-hidden="true" className="size-5" />}
          label={t('dashboard.today.atRisk')}
          to="/app/review/notions"
          search={{ lang }}
          value={plan.at_risk_count ? t('dashboard.today.atRiskCount', { count: plan.at_risk_count }) : t('dashboard.today.noRisk')}
          detail={plan.at_risk.length ? plan.at_risk.slice(0, 3).map((n) => n.front).join(', ') : t('dashboard.today.noRiskHint')}
        />
        <Step
          icon={<Layers aria-hidden="true" className="size-5" />}
          label={t('dashboard.today.review')}
          to="/app/review"
          search={{ lang }}
          value={toReview ? t('memory.toReview', { count: toReview }) : t('memory.allDoneShort')}
          detail={toReview ? t('dashboard.today.reviewHint', { due: plan.due_today, fresh: plan.new_today }) : t('dashboard.today.reviewDone')}
        />
        <Step
          icon={<MessagesSquare aria-hidden="true" className="size-5" />}
          label={t('dashboard.today.use')}
          to="/app/speak"
          search={{ lang }}
          value={rec ? rec.situation.title_fr : t('dashboard.today.noSituation')}
          detail={
            rec
              ? t(`speak.reason.${rec.reason}`)
              : plan.path_communication_enabled
                ? t('dashboard.today.noSituationHint')
                : t('dashboard.today.pathOff')
          }
        />
      </ul>
    </section>
  )
}

function Step({
  icon,
  label,
  value,
  detail,
  to,
  params,
  search,
}: {
  icon: ReactNode
  label: string
  value: string
  detail: string
  to: '/app/learn' | '/app/learn/lessons/$lessonId' | '/app/review' | '/app/review/notions' | '/app/speak'
  params?: { lessonId: string }
  search?: { lang: string }
}) {
  return (
    <li>
      <Link
        to={to}
        params={params as never}
        search={search as never}
        className="border-line bg-surface hover:border-primary/40 focus-visible:outline-primary flex h-full flex-col gap-2 rounded-[var(--radius-lg)] border p-4 transition-colors focus-visible:outline-2 focus-visible:outline-offset-2"
      >
        <span className="text-muted flex items-center gap-2 text-sm font-medium">
          <span className="bg-primary/10 text-primary grid size-8 shrink-0 place-items-center rounded-[var(--radius-md)]">{icon}</span>
          {label}
        </span>
        <span className="font-semibold">{value}</span>
        <span className="text-muted text-sm">{detail}</span>
      </Link>
    </li>
  )
}
