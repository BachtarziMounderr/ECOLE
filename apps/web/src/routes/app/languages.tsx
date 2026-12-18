import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute } from '@tanstack/react-router'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { PageHeader, Section } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/dialog'
import { Checkbox } from '@/components/ui/field'
import { SelectField } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { LANGUAGES_KEY, LanguageCard, type LearnerLanguage } from '@/features/learn/languages'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'

export const Route = createFileRoute('/app/languages')({ component: Languages })

/** §22: several languages, each with its own level, paths and history. */
function Languages() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const languages = useQuery({ queryKey: LANGUAGES_KEY, queryFn: () => unwrap(api.GET('/api/v1/learning/languages')) })
  const [archiving, setArchiving] = useState<LearnerLanguage | null>(null)
  const archive = useMutation({
    mutationFn: (code: string) => unwrap(api.DELETE('/api/v1/learning/languages/{code}', { params: { path: { code } } })),
    onSuccess: async () => {
      toast.success(t('languages.archived', { language: archiving?.name_fr ?? '' }))
      setArchiving(null)
      await queryClient.invalidateQueries({ queryKey: ['learning'] })
    },
  })
  const active = languages.data?.languages.filter((l) => !l.archived) ?? []
  const stopped = languages.data?.languages.filter((l) => l.archived) ?? []
  return (
    <div className="flex max-w-4xl flex-col gap-8">
      <PageHeader title={t('languages.title')} description={t('languages.description')} />
      {languages.isPending ? <Skeleton className="h-64" /> : null}
      {languages.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {languages.data ? (
        <>
          {active.length ? (
            <ul className="grid gap-5 md:grid-cols-2">
              {active.map((language) => (
                <LanguageCard key={language.language_code} language={language} onArchive={() => setArchiving(language)} />
              ))}
            </ul>
          ) : (
            <p className="border-line-strong text-muted rounded-[var(--radius-lg)] border border-dashed p-6">{t('languages.none')}</p>
          )}
          <AddLanguage available={languages.data.available} stopped={stopped} />
        </>
      ) : null}
      <ConfirmDialog
        open={archiving !== null}
        onOpenChange={(open) => (open ? null : setArchiving(null))}
        title={t('languages.archiveTitle', { language: archiving?.name_fr ?? '' })}
        description={t('languages.archiveHelp')}
        confirmLabel={t('languages.archive')}
        tone="danger"
        loading={archive.isPending}
        onConfirm={() => archiving && archive.mutate(archiving.language_code)}
      />
      {archive.isError ? <Alert tone="error">{errorMessage(archive.error, t)}</Alert> : null}
    </div>
  )
}

function AddLanguage({
  available,
  stopped,
}: {
  available: { code: string; name_fr: string }[]
  stopped: LearnerLanguage[]
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const choices = available.map((l) => ({ value: l.code, label: stopped.some((s) => s.language_code === l.code) ? t('languages.resume', { language: l.name_fr }) : l.name_fr }))
  const [code, setCode] = useState('')
  const [school, setSchool] = useState(true)
  const [talk, setTalk] = useState(true)
  const add = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST('/api/v1/learning/languages', {
          body: { language_code: code, path_school_enabled: school, path_communication_enabled: talk },
        }),
      ),
    onSuccess: async (data) => {
      toast.success(t('languages.added', { language: data.name_fr }))
      setCode('')
      await queryClient.invalidateQueries({ queryKey: ['learning'] })
    },
  })
  if (!choices.length) return null
  const selected = choices.some((c) => c.value === code) ? code : ''
  return (
    <Section title={t('languages.addTitle')} description={t('languages.addHelp')}>
      <form
        noValidate
        className="border-line bg-surface flex flex-col gap-4 rounded-[var(--radius-lg)] border p-5"
        onSubmit={(e) => {
          e.preventDefault()
          add.mutate()
        }}
      >
        <SelectField
          label={t('languages.language')}
          value={selected}
          onChange={(e) => setCode(e.target.value)}
        >
          <option value="">{t('languages.choose')}</option>
          {choices.map((c) => (
            <option key={c.value} value={c.value}>
              {c.label}
            </option>
          ))}
        </SelectField>
        <Checkbox label={t('languages.pathCommunication')} checked={talk} onChange={(e) => setTalk(e.target.checked)} />
        <Checkbox label={t('languages.pathSchool')} checked={school} onChange={(e) => setSchool(e.target.checked)} />
        {!school && !talk ? <p className="text-danger text-sm font-medium">{t('languages.onePath')}</p> : null}
        {add.isError ? <Alert tone="error">{errorMessage(add.error, t)}</Alert> : null}
        <div>
          <Button type="submit" disabled={!selected || (!school && !talk)} loading={add.isPending}>
            {t('languages.add')}
          </Button>
        </div>
      </form>
    </Section>
  )
}
