import { createFileRoute, Link } from '@tanstack/react-router'
import { ArrowLeft } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { PageHeader, Section } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { BlockView } from '@/features/content/blocks'
import { validateLangSearch } from '@/features/memory/memory'
import { OfflineExerciseCard, useStoredPackage } from '@/features/offline/offline'

export const Route = createFileRoute('/app/offline/lessons/$lessonId')({ component: OfflineLesson, validateSearch: validateLangSearch })

/** A downloaded lesson: its text, examples and vocabulary, and its deterministic practice
 * exercises (§34). Documents, audio generation, free texts and the assessment need a connection. */
function OfflineLesson() {
  const { t } = useTranslation()
  const { lessonId } = Route.useParams()
  const { lang } = Route.useSearch()
  const stored = useStoredPackage(lang)
  const lesson = stored?.data.lessons.find((l) => l.id === lessonId)
  return (
    <div className="flex max-w-3xl flex-col gap-8">
      <Link to="/app/offline" className="text-primary inline-flex items-center gap-1 text-sm font-medium underline-offset-4 hover:underline">
        <ArrowLeft className="size-4" /> {t('offline.title')}
      </Link>
      {lesson && lang ? (
        <>
          <PageHeader title={lesson.title} description={lesson.objective} />
          <Alert>{t('offline.lessonNote')}</Alert>
          {lesson.blocks.length ? (
            <div className="flex flex-col gap-8" lang={lang}>
              {lesson.blocks.map((block) => (
                <BlockView key={block.id} block={block} language={lang} renderDocument={() => null} />
              ))}
            </div>
          ) : null}
          <Section title={t('learn.practiceTitle')}>
            {lesson.exercises.length ? (
              <div className="flex flex-col gap-4">
                {lesson.exercises.map((exercise, index) => (
                  <OfflineExerciseCard key={exercise.id} exercise={exercise} index={index} language={lang} lessonTitle={lesson.title} />
                ))}
              </div>
            ) : (
              <p className="text-muted">{t('offline.noExercise')}</p>
            )}
          </Section>
        </>
      ) : (
        <Alert>{t('offline.noPackage')}</Alert>
      )}
    </div>
  )
}
