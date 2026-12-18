import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { BookOpen, ClipboardCheck, MessagesSquare } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { Alert } from '@/components/ui/alert'
import { Badge, LevelBadge } from '@/components/ui/badge'
import { Button, buttonVariants } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/field'
import type { components } from '@lingua/api-client'
import { api, unwrap } from '@/lib/api'
import { cn } from '@/lib/cn'
import { errorMessage } from '@/lib/errors'

export type LearnerLanguage = components['schemas']['LearnerLanguageOut']
export const LANGUAGES_KEY = ['learning', 'languages'] as const

export function useLanguageMutations() {
  const queryClient = useQueryClient()
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['learning'] })
  const beginner = useMutation({
    mutationFn: (code: string) =>
      unwrap(api.POST('/api/v1/learning/languages/{code}/placement', { params: { path: { code } }, body: { mode: 'complete_beginner' } })),
    onSuccess: refresh,
  })
  const paths = useMutation({
    mutationFn: ({ code, body }: { code: string; body: { path_school_enabled?: boolean; path_communication_enabled?: boolean } }) =>
      unwrap(api.PATCH('/api/v1/learning/languages/{code}', { params: { path: { code } }, body })),
    onSuccess: refresh,
  })
  const accept = useMutation({
    mutationFn: (sessionId: string) =>
      unwrap(api.POST('/api/v1/learning/placement/{session_id}/accept', { params: { path: { session_id: sessionId } } })),
    onSuccess: refresh,
  })
  return { beginner, paths, accept, refresh }
}

/** One language the learner studies: level and where it comes from, the two paths, and the next
 * step (placement test, complete beginner, a result to accept). */
export function LanguageCard({ language, onArchive }: { language: LearnerLanguage; onArchive?: () => void }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { beginner, paths, accept } = useLanguageMutations()
  const pending = language.placement
  const testInProgress = pending?.status === 'in_progress'
  const resultWaiting = pending?.status === 'completed' && pending.result_level
  const error = beginner.error ?? paths.error ?? accept.error
  const schoolPath = language.school_path
  return (
    <li className="border-line bg-surface flex flex-col gap-4 rounded-[var(--radius-lg)] border p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="font-display text-xl font-semibold">{language.name_fr}</h3>
        {language.level ? (
          <span className="flex items-center gap-2 text-sm">
            <LevelBadge level={language.level} />
            <span className="text-muted">{t(`languages.source.${language.level_source ?? 'none'}`)}</span>
          </span>
        ) : (
          <Badge className="border-highlight/60 bg-highlight/15">{t('languages.noLevel')}</Badge>
        )}
      </div>

      {!language.level ? (
        <div className="flex flex-col gap-3">
          <p className="text-sm">{t('languages.levelHelp')}</p>
          <div className="flex flex-wrap gap-3">
            <Link
              to="/app/placement/$code"
              params={{ code: language.language_code }}
              className={buttonVariants({ variant: 'primary' })}
            >
              <ClipboardCheck aria-hidden="true" />
              {testInProgress ? t('languages.resumeTest') : t('languages.takeTest')}
            </Link>
            <Button
              variant="secondary"
              loading={beginner.isPending}
              onClick={() =>
                beginner.mutate(language.language_code, {
                  onSuccess: () => toast.success(t('languages.beginnerDone', { language: language.name_fr })),
                })
              }
            >
              {t('placement.beginner')}
            </Button>
          </div>
        </div>
      ) : null}

      {language.level && resultWaiting ? (
        <Alert tone="info">
          <p>{t('languages.resultWaiting', { level: pending.result_level, current: language.level })}</p>
          <div className="mt-3 flex flex-wrap gap-3">
            <Button size="sm" loading={accept.isPending} onClick={() => accept.mutate(pending.id)}>
              {t('placement.accept', { level: pending.result_level })}
            </Button>
          </div>
        </Alert>
      ) : null}

      <fieldset className="flex flex-col gap-3">
        <legend className="text-muted mb-1 text-sm font-medium">{t('languages.paths')}</legend>
        <Checkbox
          label={
            <span className="flex flex-col">
              <span className="flex items-center gap-2 font-medium">
                <MessagesSquare className="size-4" aria-hidden="true" /> {t('languages.pathCommunication')}
              </span>
              <span className="text-muted">{t('languages.pathCommunicationHelp')}</span>
            </span>
          }
          checked={language.path_communication_enabled}
          disabled={paths.isPending}
          onChange={(e) => paths.mutate({ code: language.language_code, body: { path_communication_enabled: e.target.checked } })}
        />
        <Checkbox
          label={
            <span className="flex flex-col">
              <span className="flex items-center gap-2 font-medium">
                <BookOpen className="size-4" aria-hidden="true" /> {t('languages.pathSchool')}
              </span>
              <span className={cn(schoolPath === 'unavailable' ? 'text-muted' : 'text-success')}>
                {schoolPath === 'school'
                  ? t('languages.p1School')
                  : schoolPath === 'library'
                    ? t('languages.p1Library', { count: language.library_course_count })
                    : t('languages.p1Unavailable')}
              </span>
            </span>
          }
          checked={language.path_school_enabled}
          disabled={paths.isPending}
          onChange={(e) => paths.mutate({ code: language.language_code, body: { path_school_enabled: e.target.checked } })}
        />
      </fieldset>

      {error ? <Alert tone="error">{errorMessage(error, t)}</Alert> : null}

      {language.level ? (
        <div className="border-line flex flex-wrap items-center gap-3 border-t pt-4">
          <Link
            to="/app/placement/$code"
            params={{ code: language.language_code }}
            className={buttonVariants({ variant: 'secondary', size: 'sm' })}
          >
            {testInProgress ? t('languages.resumeTest') : t('languages.retakeTest')}
          </Link>
          {onArchive && !language.managed_by_school ? (
            <Button variant="ghost" size="sm" onClick={onArchive}>
              {t('languages.archive')}
            </Button>
          ) : null}
          {language.managed_by_school ? <p className="text-muted text-sm">{t('languages.managedBySchool')}</p> : null}
          {language.path_school_enabled && schoolPath !== 'unavailable' ? (
            <Button variant="link" size="sm" onClick={() => void navigate({ to: '/app/learn' })}>
              {t('languages.openCourses')}
            </Button>
          ) : null}
        </div>
      ) : null}
    </li>
  )
}
