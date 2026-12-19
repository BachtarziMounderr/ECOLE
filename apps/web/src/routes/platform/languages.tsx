import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute } from '@tanstack/react-router'
import { Plus } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { PageHeader, Section, Table } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { LevelBadge, StatusBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Dialog } from '@/components/ui/dialog'
import { TextField } from '@/components/ui/field'
import { Skeleton } from '@/components/ui/skeleton'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'

export const Route = createFileRoute('/platform/languages')({ component: LanguagesPage })

function LanguagesPage() {
  const { t } = useTranslation()
  return (
    <div className="flex flex-col gap-10">
      <PageHeader title={t('platform.languages.title')} description={t('platform.languages.description')} />
      <LanguagesSection />
      <LevelsSection />
    </div>
  )
}

function LanguagesSection() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [adding, setAdding] = useState(false)
  const [voiceFor, setVoiceFor] = useState<{ code: string; name_fr: string; tts_voice_default: string | null } | null>(null)
  const voice = useMutation({
    mutationFn: (v: { code: string; voice: string }) =>
      unwrap(
        api.PATCH('/api/v1/platform/languages/{code}', { params: { path: { code: v.code } }, body: { tts_voice_default: v.voice || null } }),
      ),
    onSuccess: async () => {
      toast.success(t('platform.languages.languageSaved'))
      setVoiceFor(null)
      await queryClient.invalidateQueries({ queryKey: ['platform', 'languages'] })
    },
  })
  const languages = useQuery({ queryKey: ['platform', 'languages'], queryFn: () => unwrap(api.GET('/api/v1/platform/languages')) })
  const toggle = useMutation({
    mutationFn: (v: { code: string; is_active: boolean }) =>
      unwrap(api.PATCH('/api/v1/platform/languages/{code}', { params: { path: { code: v.code } }, body: { is_active: v.is_active } })),
    onSuccess: async () => {
      toast.success(t('platform.languages.languageSaved'))
      await queryClient.invalidateQueries({ queryKey: ['platform', 'languages'] })
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  const create = useMutation({
    mutationFn: (body: { code: string; name_fr: string; native_name: string }) => unwrap(api.POST('/api/v1/platform/languages', { body })),
    onSuccess: async () => {
      toast.success(t('platform.languages.languageSaved'))
      setAdding(false)
      await queryClient.invalidateQueries({ queryKey: ['platform', 'languages'] })
    },
  })
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const data = new FormData(e.currentTarget)
    create.mutate({
      code: String(data.get('code') ?? '').trim().toLowerCase(),
      name_fr: String(data.get('name_fr') ?? '').trim(),
      native_name: String(data.get('native_name') ?? '').trim(),
    })
  }
  return (
    <Section
      title={t('nav.platform.languages')}
      actions={
        <Button variant="secondary" onClick={() => setAdding(true)}>
          <Plus /> {t('platform.languages.add')}
        </Button>
      }
    >
      {languages.isPending ? <Skeleton className="h-24" /> : null}
      {languages.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {languages.data ? (
        <Table label={t('nav.platform.languages')}>
          <thead>
            <tr>
              <th scope="col">{t('platform.languages.code')}</th>
              <th scope="col">{t('platform.languages.nameFr')}</th>
              <th scope="col">{t('platform.languages.native')}</th>
              <th scope="col">{t('platform.languages.voice')}</th>
              <th scope="col">{t('platform.schools.statusFilter')}</th>
              <th scope="col">
                <span className="sr-only">{t('platform.audit.action')}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {languages.data.map((l) => (
              <tr key={l.code}>
                <td className="font-mono">{l.code}</td>
                <td>{l.name_fr}</td>
                <td lang={l.code}>{l.native_name}</td>
                <td>
                  <Button size="sm" variant="ghost" onClick={() => setVoiceFor(l)} aria-label={`${t('platform.languages.editVoice')} : ${l.name_fr}`}>
                    {l.tts_voice_default ?? t('platform.languages.voiceDefault')}
                  </Button>
                </td>
                <td>
                  <StatusBadge status={l.is_active ? 'active' : 'archived'} label={l.is_active ? t('status.active') : t('common.no')} />
                </td>
                <td className="text-end">
                  <Button
                    size="sm"
                    variant="secondary"
                    loading={toggle.isPending && toggle.variables.code === l.code}
                    onClick={() => toggle.mutate({ code: l.code, is_active: !l.is_active })}
                    aria-label={`${l.is_active ? t('platform.languages.deactivate') : t('platform.languages.activate')} : ${l.name_fr}`}
                  >
                    {l.is_active ? t('platform.languages.deactivate') : t('platform.languages.activate')}
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
      ) : null}
      <Dialog
        open={voiceFor !== null}
        onOpenChange={(open) => (open ? null : setVoiceFor(null))}
        title={t('platform.languages.voiceTitle', { language: voiceFor?.name_fr ?? '' })}
        description={t('platform.languages.voiceHint')}
        footer={
          <>
            <Button variant="secondary" onClick={() => setVoiceFor(null)}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" form="language-voice" loading={voice.isPending}>
              {t('common.save')}
            </Button>
          </>
        }
      >
        <form
          id="language-voice"
          onSubmit={(e) => {
            e.preventDefault()
            if (voiceFor) voice.mutate({ code: voiceFor.code, voice: String(new FormData(e.currentTarget).get('voice') ?? '').trim() })
          }}
        >
          {voice.isError ? <Alert tone="error">{errorMessage(voice.error, t)}</Alert> : null}
          <TextField name="voice" label={t('platform.languages.voice')} defaultValue={voiceFor?.tts_voice_default ?? ''} maxLength={80} optional />
        </form>
      </Dialog>
      <Dialog
        open={adding}
        onOpenChange={setAdding}
        title={t('platform.languages.add')}
        description={t('platform.languages.addHint')}
        footer={
          <>
            <Button variant="secondary" onClick={() => setAdding(false)}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" form="add-language" loading={create.isPending}>
              {t('platform.languages.add')}
            </Button>
          </>
        }
      >
        <form id="add-language" onSubmit={submit} className="flex flex-col gap-4">
          {create.isError ? <Alert tone="error">{errorMessage(create.error, t)}</Alert> : null}
          <TextField name="code" label={t('platform.languages.code')} required pattern="[a-z]{2,3}" maxLength={3} className="[&_input]:font-mono" />
          <TextField name="name_fr" label={t('platform.languages.nameFr')} required maxLength={80} />
          <TextField name="native_name" label={t('platform.languages.native')} required maxLength={80} />
        </form>
      </Dialog>
    </Section>
  )
}

function LevelsSection() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const levels = useQuery({ queryKey: ['platform', 'levels'], queryFn: () => unwrap(api.GET('/api/v1/platform/levels')) })
  const save = useMutation({
    mutationFn: (v: { code: string; label_fr: string; description_fr: string }) =>
      unwrap(
        api.PATCH('/api/v1/platform/levels/{code}', {
          params: { path: { code: v.code } },
          body: { label_fr: v.label_fr, description_fr: v.description_fr },
        }),
      ),
    onSuccess: async (lv) => {
      toast.success(t('platform.languages.levelSaved', { code: lv.code }))
      await queryClient.invalidateQueries({ queryKey: ['platform', 'levels'] })
    },
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  return (
    <Section title={t('platform.languages.levels')} description={t('platform.languages.levelsDescription')}>
      {levels.isPending ? <Skeleton className="h-64" /> : null}
      {levels.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      <div className="grid gap-4 lg:grid-cols-2">
        {levels.data?.map((lv) => (
          <form
            key={lv.code}
            aria-label={lv.code}
            className="border-line bg-surface flex flex-col gap-3 rounded-[var(--radius-md)] border p-4"
            onSubmit={(e) => {
              e.preventDefault()
              const data = new FormData(e.currentTarget)
              save.mutate({
                code: lv.code,
                label_fr: String(data.get('label_fr') ?? '').trim(),
                description_fr: String(data.get('description_fr') ?? '').trim(),
              })
            }}
          >
            <LevelBadge level={lv.code} className="self-start" />
            <TextField name="label_fr" label={t('platform.languages.label')} defaultValue={lv.label_fr} required maxLength={80} />
            <TextField name="description_fr" label={t('platform.languages.descriptionField')} defaultValue={lv.description_fr} required maxLength={500} />
            <Button type="submit" size="sm" variant="secondary" className="self-start" loading={save.isPending && save.variables.code === lv.code}>
              {t('common.save')}
            </Button>
          </form>
        ))}
      </div>
    </Section>
  )
}
