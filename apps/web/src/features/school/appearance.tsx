import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { PHOTOS } from '@/components/media/photos'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { TextField } from '@/components/ui/field'
import { Skeleton } from '@/components/ui/skeleton'
import { Panel, PanelTitle } from '@/features/dashboard/hero'
import { refreshSchool } from '@/features/school/shared'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { ACCENTS, SCHOOL_PHOTOS, type AccentKey, type SchoolPhotoKey } from '@/lib/school-theme'

/**
 * "Apparence de l'école" (school administration): the display name, the main colour and the
 * welcome photo of every space of the school. Saved with the school's settings; /me then gives
 * each member the new CSS variables (src/lib/school-theme.ts).
 */
export function AppearanceEditor({ id = 'apparence' }: { id?: string }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const school = useQuery({ queryKey: ['school', 'profile'], queryFn: () => unwrap(api.GET('/api/v1/school')) })
  const [draft, setDraft] = useState<{ name?: string; accent?: AccentKey; photo?: SchoolPhotoKey }>({})
  const save = useMutation({
    mutationFn: (body: { name: string; accent: AccentKey; photo: SchoolPhotoKey }) =>
      unwrap(api.PATCH('/api/v1/school/settings', { body: { name: body.name, appearance: { accent: body.accent, photo: body.photo } } })),
    onSuccess: async () => {
      toast.success(t('common.saved'))
      setDraft({})
      await Promise.all([refreshSchool(queryClient), queryClient.invalidateQueries({ queryKey: ['me'] })])
    },
  })
  const s = school.data
  const name = draft.name ?? s?.name ?? ''
  const accent = draft.accent ?? s?.appearance.accent ?? 'petrole'
  const photo = draft.photo ?? s?.appearance.photo ?? 'library'
  const dirty = Object.keys(draft).length > 0
  const nameError = name.trim().length < 2 ? t('form.required') : undefined
  return (
    <Panel id={id} aria-labelledby={`${id}-title`} delay={0.45} className="scroll-mt-8 gap-6">
      <div className="flex flex-col gap-1">
        <PanelTitle id={`${id}-title`}>{t('school.appearance.title')}</PanelTitle>
        <p className="text-muted max-w-[44rem]">{t('school.appearance.description')}</p>
      </div>
      {school.isPending ? <Skeleton className="h-40" /> : null}
      {school.isError ? <Alert tone="error">{t('common.loadError')}</Alert> : null}
      {s ? (
        <form
          noValidate
          className="grid gap-x-10 gap-y-6 lg:grid-cols-[minmax(0,18rem)_auto_minmax(0,1fr)]"
          onSubmit={(e) => {
            e.preventDefault()
            if (!nameError) save.mutate({ name: name.trim(), accent, photo })
          }}
        >
          <TextField
            label={t('school.appearance.name')}
            value={name}
            maxLength={150}
            error={dirty && nameError ? nameError : undefined}
            onChange={(e) => setDraft((d) => ({ ...d, name: e.target.value }))}
          />
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-2 text-sm font-semibold">{t('school.appearance.accent')}</legend>
            <div className="flex flex-wrap gap-2.5">
              {(Object.keys(ACCENTS) as AccentKey[]).map((key) => (
                <label key={key} className="relative cursor-pointer" title={t(`school.appearance.accents.${key}`)}>
                  <input
                    type="radio"
                    name={`${id}-accent`}
                    value={key}
                    checked={accent === key}
                    onChange={() => setDraft((d) => ({ ...d, accent: key }))}
                    className="peer sr-only"
                  />
                  <span
                    aria-hidden="true"
                    className="ring-offset-surface peer-checked:ring-fg peer-focus-visible:outline-focus grid size-11 place-items-center rounded-full text-white ring-offset-2 peer-checked:ring-[3px] peer-focus-visible:outline-3 peer-focus-visible:outline-offset-4 [&>svg]:opacity-0 peer-checked:[&>svg]:opacity-100"
                    style={{ backgroundColor: ACCENTS[key].hex }}
                  >
                    <Check className="size-5" />
                  </span>
                  <span className="sr-only">{t(`school.appearance.accents.${key}`)}</span>
                </label>
              ))}
            </div>
          </fieldset>
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-2 text-sm font-semibold">{t('school.appearance.photo')}</legend>
            <div className="grid grid-cols-3 gap-3">
              {(Object.keys(SCHOOL_PHOTOS) as SchoolPhotoKey[]).map((key) => {
                const p = PHOTOS[SCHOOL_PHOTOS[key]]
                return (
                  <label key={key} className="flex cursor-pointer flex-col gap-1.5">
                    <input
                      type="radio"
                      name={`${id}-photo`}
                      value={key}
                      checked={photo === key}
                      onChange={() => setDraft((d) => ({ ...d, photo: key }))}
                      className="peer sr-only"
                    />
                    <img
                      src={p.src}
                      alt=""
                      loading="lazy"
                      className="ring-offset-surface peer-checked:ring-primary peer-focus-visible:outline-focus aspect-[4/3] w-full rounded-[14px] object-cover ring-offset-2 peer-checked:ring-[3px] peer-focus-visible:outline-3 peer-focus-visible:outline-offset-4"
                      style={{ objectPosition: p.focus ?? 'center' }}
                    />
                    <span className="text-sm font-medium peer-checked:font-bold">{t(`school.appearance.photos.${key}`)}</span>
                  </label>
                )
              })}
            </div>
          </fieldset>
          <div className="flex flex-wrap items-center gap-4 lg:col-span-3">
            <Button type="submit" disabled={!dirty || Boolean(nameError)} loading={save.isPending}>
              {t('common.save')}
            </Button>
            {dirty ? (
              <Button type="button" variant="ghost" onClick={() => setDraft({})}>
                {t('common.cancel')}
              </Button>
            ) : null}
            <p className="text-muted text-sm">{t('school.appearance.studentsNote')}</p>
          </div>
          {save.isError ? (
            <Alert tone="error" className="lg:col-span-3">
              {errorMessage(save.error, t)}
            </Alert>
          ) : null}
        </form>
      ) : null}
    </Panel>
  )
}
