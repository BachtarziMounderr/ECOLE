import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { PageHeader } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Button, buttonVariants } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/field'
import { Skeleton } from '@/components/ui/skeleton'
import { LANGUAGES_KEY, LanguageCard } from '@/features/learn/languages'
import { api, unwrap } from '@/lib/api'
import { cn } from '@/lib/cn'
import { errorMessage } from '@/lib/errors'

export const Route = createFileRoute('/app/onboarding')({ component: Onboarding })

interface Choice {
  school: boolean
  talk: boolean
}

/** §26: an autonomous learner chooses one or more languages, the paths for each, then takes the
 * placement test or declares themselves a complete beginner (A1). */
function Onboarding() {
  const { t } = useTranslation()
  const languages = useQuery({ queryKey: LANGUAGES_KEY, queryFn: () => unwrap(api.GET('/api/v1/learning/languages')) })
  const active = languages.data?.languages.filter((l) => !l.archived) ?? []
  const step = active.length ? 2 : 1
  return (
    <div className="flex max-w-4xl flex-col gap-8">
      <PageHeader title={t('onboarding.title')} description={t('onboarding.description')} />
      <ol className="flex flex-wrap gap-3 text-sm" aria-label={t('onboarding.steps')}>
        {[t('onboarding.step1'), t('onboarding.step2')].map((label, i) => (
          <li
            key={label}
            aria-current={step === i + 1 ? 'step' : undefined}
            className={cn(
              'flex items-center gap-2 rounded-full border px-3 py-1.5',
              step === i + 1 ? 'border-primary bg-primary/10 font-medium' : 'border-line text-muted',
            )}
          >
            <span className="font-mono">{i + 1}</span> {label}
          </li>
        ))}
      </ol>
      {languages.isPending ? <Skeleton className="h-64" /> : null}
      {languages.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {languages.data && step === 1 ? <ChooseLanguages available={languages.data.available} /> : null}
      {languages.data && step === 2 ? (
        <section aria-labelledby="levels" className="flex flex-col gap-5">
          <h2 id="levels" className="font-display text-2xl font-semibold">
            {t('onboarding.levelsTitle')}
          </h2>
          <ul className="grid gap-5 md:grid-cols-2">
            {active.map((language) => (
              <LanguageCard key={language.language_code} language={language} />
            ))}
          </ul>
          {languages.data.needs_onboarding ? (
            <p className="text-muted">{t('onboarding.levelsHelp')}</p>
          ) : (
            <div className="flex flex-wrap items-center gap-4">
              <Link to="/app" className={buttonVariants({ variant: 'primary', size: 'lg' })}>
                {t('onboarding.done')}
              </Link>
              <Link to="/app/languages" className="text-primary text-sm font-medium underline-offset-4 hover:underline">
                {t('onboarding.moreLanguages')}
              </Link>
            </div>
          )}
        </section>
      ) : null}
    </div>
  )
}

function ChooseLanguages({ available }: { available: { code: string; name_fr: string; native_name: string }[] }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [chosen, setChosen] = useState<Record<string, Choice>>({})
  const codes = Object.keys(chosen)
  const invalid = codes.some((code) => !chosen[code]?.school && !chosen[code]?.talk)
  const save = useMutation({
    mutationFn: async () => {
      for (const code of codes) {
        const choice = chosen[code] ?? { school: true, talk: true }
        await unwrap(
          api.POST('/api/v1/learning/languages', {
            body: { language_code: code, path_school_enabled: choice.school, path_communication_enabled: choice.talk },
          }),
        )
      }
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['learning'] }),
  })
  const toggle = (code: string, on: boolean) =>
    setChosen((all) =>
      on ? { ...all, [code]: { school: true, talk: true } } : Object.fromEntries(Object.entries(all).filter(([key]) => key !== code)),
    )
  return (
    <form
      noValidate
      className="flex flex-col gap-5"
      onSubmit={(e) => {
        e.preventDefault()
        save.mutate()
      }}
    >
      <fieldset className="flex flex-col gap-4">
        <legend className="font-display mb-2 text-2xl font-semibold">{t('onboarding.languagesTitle')}</legend>
        <p className="text-muted -mt-2">{t('onboarding.languagesHelp')}</p>
        <ul className="grid gap-4 md:grid-cols-2">
          {available.map((language) => {
            const choice = chosen[language.code]
            return (
              <li
                key={language.code}
                className={cn(
                  'bg-surface flex flex-col gap-4 rounded-[var(--radius-lg)] border p-5',
                  choice ? 'border-primary' : 'border-line',
                )}
              >
                <Checkbox
                  label={
                    <span className="flex flex-col">
                      <span className="font-display text-lg font-semibold">{language.name_fr}</span>
                      <span className="text-muted" lang={language.code}>
                        {language.native_name}
                      </span>
                    </span>
                  }
                  checked={choice !== undefined}
                  onChange={(e) => toggle(language.code, e.target.checked)}
                />
                {choice ? (
                  <fieldset className="border-line ms-8 flex flex-col gap-3 border-s ps-4">
                    <legend className="text-muted mb-1 text-sm font-medium">{t('languages.paths')}</legend>
                    <Checkbox
                      label={
                        <span className="flex flex-col">
                          <span className="font-medium">{t('languages.pathCommunication')}</span>
                          <span className="text-muted">{t('languages.pathCommunicationHelp')}</span>
                        </span>
                      }
                      checked={choice.talk}
                      onChange={(e) => setChosen((all) => ({ ...all, [language.code]: { ...choice, talk: e.target.checked } }))}
                    />
                    <Checkbox
                      label={
                        <span className="flex flex-col">
                          <span className="font-medium">{t('languages.pathSchool')}</span>
                          <span className="text-muted">{t('onboarding.p1Help')}</span>
                        </span>
                      }
                      checked={choice.school}
                      onChange={(e) => setChosen((all) => ({ ...all, [language.code]: { ...choice, school: e.target.checked } }))}
                    />
                    {!choice.school && !choice.talk ? <p className="text-danger text-sm font-medium">{t('languages.onePath')}</p> : null}
                  </fieldset>
                ) : null}
              </li>
            )
          })}
        </ul>
      </fieldset>
      {save.isError ? <Alert tone="error">{errorMessage(save.error, t)}</Alert> : null}
      <div>
        <Button type="submit" size="lg" disabled={!codes.length || invalid} loading={save.isPending}>
          {t('onboarding.continue')}
        </Button>
      </div>
    </form>
  )
}
