import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { ArrowRight } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import type { components } from '@lingua/api-client'
import { PHOTOS, PhotoCredits, coverFor } from '@/components/media/photos'
import { Alert } from '@/components/ui/alert'
import { Skeleton } from '@/components/ui/skeleton'
import { Panel, ShareBar } from '@/features/dashboard/hero'
import { api, unwrap } from '@/lib/api'
import { cn } from '@/lib/cn'

type DashboardLanguage = components['schemas']['DashboardLanguage']

export const DASHBOARD_KEY = ['progress', 'dashboard'] as const
export const CEFR = ['A1', 'A2', 'B1', 'B2', 'C1', 'C2'] as const

export function useDashboard() {
  return useQuery({ queryKey: DASHBOARD_KEY, queryFn: () => unwrap(api.GET('/api/v1/progress/dashboard')) })
}

/**
 * REQ-GEN-007 / §45: for each language, what to learn, what may be forgotten, what to review
 * today and how to use it, each one click from the page that does it.
 */
export function TodayPlan() {
  const { t } = useTranslation()
  const dashboard = useDashboard()
  if (dashboard.isPending) return <Skeleton className="h-48 rounded-[var(--radius-lg)]" />
  if (dashboard.isError) return <Alert tone="error">{t('common.loadError')}</Alert>
  const languages = dashboard.data.languages
  if (!languages.length) return null
  return (
    <>
      <Panel aria-labelledby="today-title" delay={0.15} className="gap-6">
        <div className="flex flex-col gap-1">
          <h2 id="today-title" className="font-display text-[2.125rem] leading-tight font-semibold tracking-[-0.02em]">
            {t('dashboard.today.title')}
          </h2>
          <p className="text-muted">{t('dashboard.today.description')}</p>
        </div>
        <ul className="flex flex-col gap-5">
          {languages.map((l) => (
            <li key={l.language_code} className="flex flex-wrap items-center gap-x-12 gap-y-3">
              <span className="font-display flex-[1_1_10rem] text-2xl font-semibold tracking-[-0.015em]">{l.name_fr}</span>
              <CefrScale level={l.level} language={l.name_fr} />
            </li>
          ))}
        </ul>
      </Panel>
      {languages.map((l, i) => (
        <LanguagePlan key={l.language_code} plan={l} delay={0.25 + i * 0.1} />
      ))}
    </>
  )
}

function CefrScale({ level, language }: { level: string | null | undefined; language: string }) {
  const { t } = useTranslation()
  const rank = level ? CEFR.indexOf(level as (typeof CEFR)[number]) + 1 : 0
  if (!rank) {
    return (
      <Link to="/app/onboarding" className="text-primary flex-[2_1_26rem] font-semibold underline-offset-4 hover:underline">
        {t('languages.defineLevel')}
      </Link>
    )
  }
  return (
    <div role="img" aria-label={t('dashboard.today.levelScale', { language, level, rank })} className="flex flex-[2_1_26rem] flex-col gap-2.5">
      <ShareBar value={rank / CEFR.length} />
      <div aria-hidden="true" className="text-muted grid grid-cols-6 text-end text-[0.9375rem]">
        {CEFR.map((c) => (
          <span key={c} className={cn(c === level && 'text-primary font-bold')}>
            {c === level ? (
              <>
                <span className="sm:hidden">{c}</span>
                <span className="max-sm:hidden">{t('dashboard.today.yourLevel', { level: c })}</span>
              </>
            ) : (
              c
            )}
          </span>
        ))}
      </div>
    </div>
  )
}

const cardLink =
  'rise group relative flex flex-col overflow-hidden rounded-[var(--radius-lg)] focus-visible:outline-offset-4 motion-safe:transition-transform motion-safe:hover:-translate-y-0.5'

function Arrow() {
  return <ArrowRight aria-hidden="true" className="size-5 motion-safe:transition-transform motion-safe:group-hover:translate-x-1.5 rtl:-scale-x-100" />
}

function LanguagePlan({ plan, delay }: { plan: DashboardLanguage; delay: number }) {
  const { t } = useTranslation()
  const lang = plan.language_code
  const toReview = plan.due_today + plan.new_today
  const lesson = plan.next_lesson
  const rec = plan.recommendation
  const cover = coverFor(lang, lang)
  const photo = PHOTOS[cover]
  const desk = PHOTOS['cover-default']
  return (
    <section aria-labelledby={`plan-${lang}`} className="flex flex-col gap-6">
      <h3 id={`plan-${lang}`} className="sr-only">
        {plan.name_fr}
      </h3>
      <ul className="grid grid-cols-[repeat(auto-fit,minmax(min(480px,100%),1fr))] gap-6">
        <li className="flex">
          <Link to="/app/review" search={{ lang }} className={cn(cardLink, 'bg-surface min-h-[22rem] flex-1 gap-5 p-6 md:p-8')} style={{ animationDelay: `${delay}s` }}>
            <span className="flex flex-wrap items-baseline justify-between gap-3">
              <span className="font-display text-[1.75rem] font-semibold tracking-[-0.02em]">{t('dashboard.today.review')}</span>
              <span className="text-muted font-semibold">{plan.name_fr}</span>
            </span>
            <span className="bg-soft flex flex-1 flex-col items-center justify-center gap-2 rounded-[20px] p-6 text-center">
              <span className="font-display text-[clamp(2.5rem,5vw,3.75rem)] leading-none font-semibold tracking-[-0.03em] tabular-nums">{toReview}</span>
              <span className="text-lg font-semibold">{toReview ? t('memory.toReview', { count: toReview }) : t('memory.allDoneShort')}</span>
              <span className="text-muted">{toReview ? t('dashboard.today.reviewHint', { due: plan.due_today, fresh: plan.new_today }) : t('dashboard.today.reviewDone')}</span>
            </span>
            <span className="bg-primary text-primary-fg flex h-[52px] items-center justify-center gap-2 rounded-full font-semibold">
              {t('dashboard.today.reviewCta')} <Arrow />
            </span>
          </Link>
        </li>
        <li className="flex">
          <Link
            to="/app/speak"
            search={{ lang }}
            className={cn(cardLink, 'min-h-[22rem] flex-1 justify-end bg-[rgb(18_25_29)] text-white')}
            style={{ animationDelay: `${delay + 0.1}s` }}
          >
            <img
              src={photo.src}
              alt=""
              loading="lazy"
              className="absolute inset-0 size-full object-cover motion-safe:transition-transform motion-safe:duration-700 motion-safe:group-hover:scale-105"
              style={{ objectPosition: photo.focus ?? 'center 40%' }}
            />
            <span aria-hidden="true" className="absolute inset-x-0 top-[15%] bottom-0 bg-[linear-gradient(transparent,rgb(8_14_17/0.92)_60%)]" />
            <span className="relative flex flex-col gap-2 p-6 md:p-8">
              <span className="font-semibold">{t('dashboard.today.use')}</span>
              <span className="font-display text-[clamp(1.875rem,3.4vw,2.5rem)] leading-[1.05] font-semibold tracking-[-0.025em]">
                {rec ? rec.situation.title_fr : t('dashboard.today.noSituation')}
              </span>
              <span className="max-w-[28rem]">
                {rec ? t(`speak.reason.${rec.reason}`) : plan.path_communication_enabled ? t('dashboard.today.noSituationHint') : t('dashboard.today.pathOff')}
              </span>
              <span className="text-highlight flex items-center gap-2.5 pt-2.5 font-bold">
                {t('dashboard.today.speakCta')} <Arrow />
              </span>
            </span>
          </Link>
        </li>
      </ul>
      <ul className="grid grid-cols-[repeat(auto-fit,minmax(min(340px,100%),1fr))] gap-6">
        <li className="flex">
          <Link
            to="/app/review/notions"
            search={{ lang }}
            className={cn(cardLink, 'bg-highlight text-highlight-fg min-h-56 flex-1 gap-1.5 p-7')}
            style={{ animationDelay: `${delay + 0.2}s` }}
          >
            <span className="font-semibold">{t('dashboard.today.atRisk')}</span>
            <span lang={lang} className="font-display mt-auto text-[clamp(2rem,3.6vw,2.75rem)] leading-[1.1] font-semibold tracking-[-0.03em] break-words">
              {plan.at_risk[0]?.front ?? t('dashboard.today.noRisk')}
            </span>
            <span>
              {plan.at_risk_count ? t('dashboard.today.atRiskCount', { count: plan.at_risk_count }) : t('dashboard.today.noRiskHint')}
              {plan.at_risk.length > 1 ? ` · ${plan.at_risk.slice(1, 3).map((n) => n.front).join(', ')}` : ''}
            </span>
            <span className="flex items-center gap-2 pt-1 font-bold">
              {t('dashboard.today.riskCta')} <Arrow />
            </span>
          </Link>
        </li>
        <li className="flex">
          <Link
            to={lesson ? '/app/learn/lessons/$lessonId' : '/app/learn'}
            params={(lesson ? { lessonId: lesson.lesson_id } : undefined) as never}
            className={cn(cardLink, 'bg-surface min-h-56 flex-1 gap-2.5 p-7')}
            style={{ animationDelay: `${delay + 0.25}s` }}
          >
            <span aria-hidden="true" className="absolute inset-x-0 top-0 h-[104px] overflow-hidden">
              <img
                src={desk.src}
                alt=""
                loading="lazy"
                className="size-full object-cover motion-safe:transition-transform motion-safe:duration-700 motion-safe:group-hover:scale-105"
                style={{ objectPosition: 'left 45%' }}
              />
            </span>
            <span className="relative mt-[92px] font-semibold">{t('dashboard.today.learn')}</span>
            <span className="font-display relative text-2xl font-semibold tracking-[-0.015em]">{lesson ? lesson.title : t('dashboard.today.noLesson')}</span>
            <span className="text-muted relative">
              {lesson ? `${t(`dashboard.today.lessonState.${lesson.status}`)} · ${lesson.course_title}` : t('dashboard.today.noLessonHint')}
            </span>
            <span className="text-primary relative mt-auto flex items-center gap-2 font-bold">
              {lesson ? t('dashboard.today.learnCta') : t('dashboard.today.learnCtaNone')} <Arrow />
            </span>
          </Link>
        </li>
      </ul>
      <PhotoCredits keys={[cover, 'cover-default']} className="text-muted -mt-3" />
    </section>
  )
}
