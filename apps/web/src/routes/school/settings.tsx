import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute } from '@tanstack/react-router'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'
import { PageHeader, Section } from '@/components/layout/page'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { TextField } from '@/components/ui/field'
import { SelectField } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { AppearanceEditor } from '@/features/school/appearance'
import { refreshSchool } from '@/features/school/shared'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'

export const Route = createFileRoute('/school/settings')({ component: SettingsPage })

const schema = z.object({
  name: z.string().trim().min(2, 'form.required').max(150),
  timezone: z.string().min(1, 'form.required'),
  contact_email: z.union([z.email('form.invalidEmail'), z.literal('')]),
})

/** IANA zones known to the browser; the server re-checks against PostgreSQL's list. */
function timezoneOptions(current: string): string[] {
  const zones = typeof Intl.supportedValuesOf === 'function' ? Intl.supportedValuesOf('timeZone') : []
  return zones.includes(current) ? zones : [current, ...zones]
}

function SettingsPage() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const school = useQuery({ queryKey: ['school', 'profile'], queryFn: () => unwrap(api.GET('/api/v1/school')) })
  const form = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    values: {
      name: school.data?.name ?? '',
      timezone: school.data?.timezone ?? 'Africa/Algiers',
      contact_email: school.data?.contact_email ?? '',
    },
  })
  const save = useMutation({
    mutationFn: (v: z.infer<typeof schema>) => unwrap(api.PATCH('/api/v1/school/settings', { body: { name: v.name, timezone: v.timezone, contact_email: v.contact_email || null } })),
    onSuccess: async () => {
      toast.success(t('common.saved'))
      await refreshSchool(queryClient)
    },
  })
  if (school.isPending) return <Skeleton className="h-64" />
  if (school.isError) return <Alert tone="error">{t('common.loadError')}</Alert>
  const s = school.data
  const { errors, isDirty } = form.formState
  return (
    <div className="flex flex-col gap-8">
      <PageHeader title={s.name} description={t('school.settings.description')} />
      <Section title={t('school.settings.identity')}>
        <form
          noValidate
          onSubmit={form.handleSubmit((v) => save.mutate(v))}
          className="border-line bg-surface flex max-w-xl flex-col gap-4 rounded-[var(--radius-md)] border p-5"
        >
          {save.isError ? <Alert tone="error">{errorMessage(save.error, t)}</Alert> : null}
          <TextField
            label={t('school.settings.name')}
            hint={t('school.settings.nameHint')}
            error={errors.name && t(errors.name.message ?? 'form.required')}
            {...form.register('name')}
          />
          <SelectField label={t('school.settings.timezone')} hint={t('school.settings.timezoneHint')} {...form.register('timezone')}>
            {timezoneOptions(s.timezone).map((zone) => (
              <option key={zone} value={zone}>
                {zone}
              </option>
            ))}
          </SelectField>
          <TextField
            label={t('school.settings.contactEmail')}
            type="email"
            optional
            hint={t('school.settings.contactHint')}
            error={errors.contact_email && t(errors.contact_email.message ?? 'form.required')}
            {...form.register('contact_email')}
          />
          <Button type="submit" className="self-start" disabled={!isDirty} loading={save.isPending}>
            {t('common.save')}
          </Button>
        </form>
      </Section>
      <AppearanceEditor id="apparence-reglages" />
      <Languages active={s.languages.filter((l) => l.is_active).map((l) => l.code)} all={s.languages} />
    </div>
  )
}

function Languages({ active, all }: { active: string[]; all: { code: string; name_fr: string }[] }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [selected, setSelected] = useState<Set<string> | null>(null)
  const current = selected ?? new Set(active)
  const save = useMutation({
    mutationFn: () => unwrap(api.PUT('/api/v1/school/languages', { body: { languages: [...current] } })),
    onSuccess: async () => {
      toast.success(t('common.saved'))
      setSelected(null)
      await refreshSchool(queryClient)
    },
  })
  return (
    <Section title={t('school.settings.languages')} description={t('school.settings.languagesHelp')}>
      <div className="border-line bg-surface flex max-w-xl flex-col gap-4 rounded-[var(--radius-md)] border p-5">
        {save.isError ? <Alert tone="error">{errorMessage(save.error, t)}</Alert> : null}
        <fieldset className="flex flex-col gap-2">
          <legend className="sr-only">{t('school.settings.languages')}</legend>
          {all.map((l) => (
            <label key={l.code} className="flex items-center gap-3">
              <input
                type="checkbox"
                className="accent-primary size-5"
                checked={current.has(l.code)}
                onChange={(e) => {
                  const next = new Set(current)
                  if (e.target.checked) next.add(l.code)
                  else next.delete(l.code)
                  setSelected(next)
                }}
              />
              {l.name_fr}
            </label>
          ))}
        </fieldset>
        <Button className="self-start" disabled={!selected || current.size === 0} loading={save.isPending} onClick={() => save.mutate()}>
          {t('common.save')}
        </Button>
      </div>
    </Section>
  )
}
