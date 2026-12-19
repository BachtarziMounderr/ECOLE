import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute, redirect } from '@tanstack/react-router'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { BookOpen, Languages, MessagesSquare } from 'lucide-react'
import { Link } from '@tanstack/react-router'
import { Section } from '@/components/layout/page'
import { PhotoCredits, coverFor } from '@/components/media/photos'
import { Alert } from '@/components/ui/alert'
import { LevelBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { TextField } from '@/components/ui/field'
import { Skeleton } from '@/components/ui/skeleton'
import { ClassCover } from '@/features/dashboard/class-cover'
import { Hero } from '@/features/dashboard/hero'
import { TodayPlan } from '@/features/dashboard/today'
import { LANGUAGES_KEY } from '@/features/learn/languages'
import { LevelProposals } from '@/features/progress/level'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'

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
  const memberships = useQuery({ queryKey: ['me', 'memberships'], queryFn: () => unwrap(api.GET('/api/v1/me/memberships')) })
  const schools = memberships.data ?? []
  const classes = schools.flatMap((m) => m.classes.map((c) => ({ ...c, school: m.school_name })))
  return (
    <div className="flex flex-col gap-10">
      <Hero
        photo="hero-student"
        title={t('home.student.hello', { name: me.first_name })}
        lead={
          schools.length
            ? `${t('home.student.schools', { count: schools.length, list: schools.map((m) => m.school_name).join(', ') })}. ${t('dashboard.student.classCount', { count: classes.length })}`
            : t('dashboard.student.leadAutonomous')
        }
      />
      <LevelProposals />
      <TodayPlan />
      <div className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <Section title={t('home.student.classes')}>
          {memberships.isPending ? <Skeleton className="h-56" /> : null}
          {memberships.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
          {memberships.isSuccess && classes.length === 0 ? (
            <p className="border-line-strong text-muted rounded-[var(--radius-lg)] border border-dashed p-6">
              {t('dashboard.student.noClass')}
            </p>
          ) : null}
          {classes.length ? (
            <>
              <ul className="grid gap-5 sm:grid-cols-2">
                {classes.map((c) => (
                  <ClassCover
                    key={c.id}
                    id={c.id}
                    name={c.name}
                    languageCode={c.language_code}
                    level={c.cefr_level}
                    meta={
                      <>
                        <p>{c.school}</p>
                        {c.teachers.length ? <p>{t('dashboard.student.teachers', { count: c.teachers.length, list: c.teachers.join(', ') })}</p> : null}
                      </>
                    }
                    footer={
                      <Link
                        to="/app/learn"
                        className="text-primary inline-flex items-center gap-1.5 text-sm font-medium underline-offset-4 hover:underline"
                      >
                        <BookOpen className="size-4" aria-hidden="true" />
                        {t('dashboard.student.openCourses', { name: c.name })}
                      </Link>
                    }
                  />
                ))}
              </ul>
              <PhotoCredits keys={classes.map((c) => coverFor(c.language_code, c.id))} className="text-muted" />
            </>
          ) : null}
        </Section>
        <aside className="flex flex-col gap-10" aria-label={t('dashboard.aside')}>
          <Link
            to="/app/learn"
            className="border-line bg-surface hover:border-primary/40 flex gap-3 rounded-[var(--radius-lg)] border p-4 transition-colors"
          >
            <span className="bg-primary/10 text-primary grid size-9 shrink-0 place-items-center rounded-[var(--radius-md)]">
              <BookOpen aria-hidden="true" className="size-5" />
            </span>
            <span className="flex flex-col gap-0.5">
              <span className="font-medium">{t('learn.title')}</span>
              <span className="text-muted text-sm">{t('learn.dashboard')}</span>
            </span>
          </Link>
          <Link
            to="/app/speak"
            className="border-line bg-surface hover:border-primary/40 flex gap-3 rounded-[var(--radius-lg)] border p-4 transition-colors"
          >
            <span className="bg-primary/10 text-primary grid size-9 shrink-0 place-items-center rounded-[var(--radius-md)]">
              <MessagesSquare aria-hidden="true" className="size-5" />
            </span>
            <span className="flex flex-col gap-0.5">
              <span className="font-medium">{t('nav.student.speak')}</span>
              <span className="text-muted text-sm">{t('dashboard.student.speak')}</span>
            </span>
          </Link>
          <MyLanguages />
          <JoinClass />
        </aside>
      </div>
    </div>
  )
}

function JoinClass() {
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
    <Section title={t('home.student.joinTitle')} description={t('home.student.joinHelp')}>
      <form
        noValidate
        className="border-line bg-surface flex flex-col gap-3 rounded-[var(--radius-lg)] border p-5"
        onSubmit={(e) => {
          e.preventDefault()
          mutation.mutate()
        }}
      >
        <TextField
          label={t('join.code')}
          value={code}
          onChange={(e) => setCode(e.target.value.toUpperCase())}
          autoComplete="off"
          spellCheck={false}
          maxLength={40}
          className="[&_input]:font-mono [&_input]:tracking-wider"
        />
        <Button type="submit" disabled={code.trim().length < 4} loading={mutation.isPending}>
          {t('home.student.join')}
        </Button>
      </form>
      {mutation.isError ? <Alert tone="error">{errorMessage(mutation.error, t)}</Alert> : null}
    </Section>
  )
}

function MyLanguages() {
  const { t } = useTranslation()
  const languages = useQuery({ queryKey: LANGUAGES_KEY, queryFn: () => unwrap(api.GET('/api/v1/learning/languages')) })
  const active = languages.data?.languages.filter((l) => !l.archived) ?? []
  return (
    <Section title={t('languages.title')}>
      {languages.isPending ? <Skeleton className="h-24" /> : null}
      {languages.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {languages.data ? (
        <div className="border-line bg-surface flex flex-col gap-3 rounded-[var(--radius-lg)] border p-5">
          {active.length ? (
            <ul className="flex flex-col gap-2">
              {active.map((l) => (
                <li key={l.language_code} className="flex items-center justify-between gap-3">
                  <span className="font-medium">{l.name_fr}</span>
                  {l.level ? <LevelBadge level={l.level} /> : <span className="text-muted text-sm">{t('languages.noLevel')}</span>}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-muted text-sm">{t('languages.none')}</p>
          )}
          {active.some((l) => !l.level) ? (
            <Link to="/app/onboarding" className="text-primary text-sm font-medium underline-offset-4 hover:underline">
              {t('languages.defineLevel')}
            </Link>
          ) : null}
          <Link to="/app/languages" className="text-primary inline-flex items-center gap-2 text-sm font-medium underline-offset-4 hover:underline">
            <Languages className="size-4" aria-hidden="true" /> {t('languages.manage')}
          </Link>
        </div>
      ) : null}
    </Section>
  )
}
