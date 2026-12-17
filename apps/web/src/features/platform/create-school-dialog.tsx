import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Dialog } from '@/components/ui/dialog'
import { Checkbox, TextField } from '@/components/ui/field'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'

const schema = z.object({
  name: z.string().trim().min(2, 'form.required').max(150),
  slug: z
    .string()
    .trim()
    .min(3, 'form.required')
    .max(80)
    .regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/, 'platform.schools.slugHint'),
  contact_email: z.union([z.email('form.invalidEmail'), z.literal('')]),
  languages: z.array(z.string()).min(1, 'platform.schools.languagesHint'),
})
type Values = z.infer<typeof schema>

/** "École Les Pins d'Oran" → "ecole-les-pins-d-oran" */
export function slugify(name: string): string {
  return name
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 80)
}

export function CreateSchoolDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const languages = useQuery({
    queryKey: ['platform', 'languages'],
    queryFn: () => unwrap(api.GET('/api/v1/platform/languages')),
    enabled: open,
  })
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { name: '', slug: '', contact_email: '', languages: [] },
  })
  const mutation = useMutation({
    mutationFn: (v: Values) =>
      unwrap(
        api.POST('/api/v1/platform/schools', {
          body: { ...v, contact_email: v.contact_email || null, timezone: 'Africa/Algiers' },
        }),
      ),
    onSuccess: async (school) => {
      await queryClient.invalidateQueries({ queryKey: ['platform'] })
      toast.success(t('platform.schools.createdToast'))
      onOpenChange(false)
      form.reset()
      await navigate({ to: '/platform/schools/$schoolId', params: { schoolId: school.id } })
    },
  })
  const { errors, dirtyFields } = form.formState
  const err = (e?: { message?: string }) => (e ? t(e.message ?? 'form.required') : undefined)
  const nameField = form.register('name')
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={t('platform.schools.create')}
      footer={
        <>
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="create-school" loading={mutation.isPending}>
            {t('platform.schools.create')}
          </Button>
        </>
      }
    >
      <form id="create-school" noValidate onSubmit={form.handleSubmit((v) => mutation.mutate(v))} className="flex flex-col gap-4">
        {mutation.isError ? <Alert tone="error">{errorMessage(mutation.error, t)}</Alert> : null}
        <TextField
          label={t('platform.schools.name')}
          error={err(errors.name)}
          {...nameField}
          onChange={(e) => {
            void nameField.onChange(e)
            if (!dirtyFields.slug) form.setValue('slug', slugify(e.target.value))
          }}
        />
        <TextField
          label={t('platform.schools.slug')}
          hint={t('platform.schools.slugHint')}
          autoCapitalize="none"
          spellCheck={false}
          className="[&_input]:font-mono"
          error={err(errors.slug)}
          {...form.register('slug')}
        />
        <TextField label={t('platform.schools.contact')} optional type="email" error={err(errors.contact_email)} {...form.register('contact_email')} />
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 text-sm font-medium">{t('platform.schools.languages')}</legend>
          {(languages.data ?? [])
            .filter((l) => l.is_active)
            .map((l) => (
              <Checkbox key={l.code} label={`${l.name_fr} (${l.native_name})`} value={l.code} {...form.register('languages')} />
            ))}
          {errors.languages ? (
            <p className="text-danger text-sm font-medium">{t(errors.languages.message ?? 'form.required')}</p>
          ) : null}
        </fieldset>
      </form>
    </Dialog>
  )
}
