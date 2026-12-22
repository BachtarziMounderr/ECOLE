import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute, redirect } from '@tanstack/react-router'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { BookOpen, Languages } from 'lucide-react'
import { Link } from '@tanstack/react-router'
import { Alert } from '@/components/ui/alert'
import { LevelBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { TextField } from '@/components/ui/field'
import { Skeleton } from '@/components/ui/skeleton'
import { DashboardBody, HERO_ACTION, Hero, Panel, PanelTitle } from '@/features/dashboard/hero'
import { TodayPlan, useDashboard } from '@/features/dashboard/today'
import { LANGUAGES_KEY } from '@/features/learn/languages'
import { LevelProposals } from '@/features/progress/level'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { schoolPhotoKey, themeFor } from '@/lib/school-theme'

export const Route = createFileRoute('/app/')({
  validateSearch: (search: Record<string, unknown>): { join?: string } =>
    typeof search.join === 'string' && search.join.length <= 40 ? { join: search.join } : {},
  // A new learner without any language starts with onboarding (§26). An invitation code in the
  // URL is handled here first: joining a class brings the class's language.
  beforeLoad: async ({ context, search }) => {
    if (search.join) return
    const languages = await context.queryClient.fetchQuery({
      queryKey: LANGUAGES_KEY,
      queryFn: () => unwrap(api.GET('/api/v1/learning/languages')),
      staleTime: 10_000,
    })
    if (languages.needs_onboarding && !languages.languages.some((l) => !l.archived)) throw redirect({ to: '/app/onboarding' })
  },
  component: Home,
})

function Home() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const theme = themeFor(me)
  const memberships = useQuery({ queryKey: ['me', 'memberships'], queryFn: () => unwrap(api.GET('/api/v1/me/memberships')) })
  const dashboard = useDashboard()
  const schools = memberships.data ?? []
  const classes = schools.flatMap((m) => m.classes.map((c) => ({ ...c, school: m.school_name })))
  const toReview = (dashboard.data?.languages ?? []).reduce((n, l) => n + l.due_today + l.new_today, 0)
  return (
    <div className="flex flex-col">
      <Hero
        credit={schoolPhotoKey(theme)}
        title={t('home.student.hello', { name: me.first_name })}
        lead={
          schools.length
            ? `${t('home.student.schools', { count: schools.length, list: schools.map((m) => m.school_name).join(', ') })}. ${t('dashboard.student.classCount', { count: classes.length })}`
            : t('dashboard.student.leadAutonomous')
        }
        actions={
          <>
            {toReview ? (
              <Link to="/app/review" className={HERO_ACTION.main}>
                {t('dashboard.student.ctaReview', { count: toReview })}
              </Link>
            ) : (
              <Link to="/app/learn" className={HERO_ACTION.main}>
                {t('dashboard.student.ctaLearn')}
              </Link>
            )}
            {memberships.isSuccess && classes.length === 0 ? (
              <a href="#join" className={HERO_ACTION.second}>
                {t('dashboard.student.ctaJoin')}
              </a>
            ) : (
              <Link to="/app/speak" className={HERO_ACTION.second}>
                {t('dashboard.student.ctaSpeak')}
              </Link>
            )}
          </>
        }
      />
      <DashboardBody>
        <LevelProposals />
        <TodayPlan />
        <div className="grid grid-cols-[repeat(auto-fit,minmax(min(340px,100%),1fr))] gap-6">
          <Panel aria-labelledby="classes-title" delay={0.5} className="gap-4">
            <PanelTitle id="classes-title" className="text-2xl">
              {t('dashboard.student.classesTitle')}
            </PanelTitle>
            {memberships.isPending ? <Skeleton className="h-24" /> : null}
            {memberships.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
            {classes.length ? (
              <ul className="divide-line flex flex-col divide-y">
                {classes.map((c) => (
                  <li key={c.id} className="flex flex-col gap-1 py-3 first:pt-0">
                    <span className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold">{c.name}</span>
                      <LevelBadge level={c.cefr_level} />
                    </span>
                    <span className="text-muted text-sm">
                      {c.school}
                      {c.teachers.length ? ` · ${t('dashboard.student.teachers', { count: c.teachers.length, list: c.teachers.join(', ') })}` : ''}
                    </span>
                    <Link to="/app/learn" className="text-primary inline-flex w-fit items-center gap-1.5 text-sm font-semibold underline-offset-4 hover:underline">
                      <BookOpen className="size-4" aria-hidden="true" />
                      {t('dashboard.student.openCourses', { name: c.name })}
                    </Link>
                  </li>
                ))}
              </ul>
            ) : null}
            <JoinClass empty={memberships.isSuccess && classes.length === 0} />
          </Panel>
          <MyLanguages />
        </div>
      </DashboardBody>
    </div>
  )
}

function JoinClass({ empty }: { empty: boolean }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const { join } = Route.useSearch()
  const [code, setCode] = useState(join ?? '')
  const mutation = useMutation({
    mutationFn: () => unwrap(api.POST('/api/v1/me/join-class', { body: { code: code.trim() } })),
    onSuccess: async (data) => {
      toast.success(t('home.student.joined', { class: data.class_name, school: data.school_name }))
      setCode('')
      await queryClient.invalidateQueries({ queryKey: ['me'] })
    },
  })
  return (
    <form
      id="join"
      noValidate
      aria-labelledby="join-title"
      className="mt-auto flex flex-col gap-3 scroll-mt-8"
      onSubmit={(e) => {
        e.preventDefault()
        mutation.mutate()
      }}
    >
      <h3 id="join-title" className="font-semibold">
        {t('home.student.joinTitle')}
      </h3>
      <p className="text-muted text-sm">{empty ? t('dashboard.student.noClass') : t('home.student.joinHelp')}</p>
      <div className="flex flex-wrap items-end gap-2.5">
        <TextField
          label={t('join.code')}
          value={code}
          onChange={(e) => setCode(e.target.value.toUpperCase())}
          autoComplete="off"
          spellCheck={false}
          maxLength={40}
          className="min-w-0 flex-[1_1_10rem] [&_input]:font-mono [&_input]:tracking-wider"
        />
        <Button type="submit" disabled={code.trim().length < 4} loading={mutation.isPending}>
          {t('home.student.join')}
        </Button>
      </div>
      {mutation.isError ? <Alert tone="error">{errorMessage(mutation.error, t)}</Alert> : null}
    </form>
  )
}

function MyLanguages() {
  const { t } = useTranslation()
  const languages = useQuery({ queryKey: LANGUAGES_KEY, queryFn: () => unwrap(api.GET('/api/v1/learning/languages')) })
  const active = languages.data?.languages.filter((l) => !l.archived) ?? []
  return (
    <Panel aria-labelledby="languages-title" delay={0.55} className="gap-4">
      <PanelTitle id="languages-title" className="text-2xl">
        {t('languages.title')}
      </PanelTitle>
      {languages.isPending ? <Skeleton className="h-24" /> : null}
      {languages.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {languages.data ? (
        <>
          {active.length ? (
            <ul className="flex flex-col gap-2.5">
              {active.map((l) => (
                <li key={l.language_code} className="flex items-center justify-between gap-3">
                  <span className="font-semibold">{l.name_fr}</span>
                  {l.level ? <LevelBadge level={l.level} /> : <span className="text-muted text-sm">{t('languages.noLevel')}</span>}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-muted text-sm">{t('languages.none')}</p>
          )}
          <div className="mt-auto flex flex-col gap-2">
            {active.some((l) => !l.level) ? (
              <Link to="/app/onboarding" className="text-primary text-sm font-semibold underline-offset-4 hover:underline">
                {t('languages.defineLevel')}
              </Link>
            ) : null}
            <Link to="/app/languages" className="text-primary inline-flex items-center gap-2 text-sm font-semibold underline-offset-4 hover:underline">
              <Languages className="size-4" aria-hidden="true" /> {t('languages.manage')}
            </Link>
          </div>
        </>
      ) : null}
    </Panel>
  )
}
