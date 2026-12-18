import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useForm, useWatch } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Dialog } from '@/components/ui/dialog'
import { Checkbox, TextField } from '@/components/ui/field'
import { SelectField } from '@/components/ui/select'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import { className, LEVELS, refreshSchool, type ClassOut } from './shared'

const schema = z.object({
  first_name: z.string().trim().min(1, 'form.required').max(100),
  last_name: z.string().trim().min(1, 'form.required').max(100),
  email: z.email('form.invalidEmail'),
  class_id: z.string().min(1, 'form.required'),
  group_id: z.string(),
  start_level: z.string(),
  student_number: z.string().trim().max(50),
  guardian_consent_attested: z.boolean(),
})
type Values = z.infer<typeof schema>

export function AddStudentDialog({
  open,
  onOpenChange,
  classes,
  defaultClassId,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  classes: ClassOut[]
  defaultClassId?: string
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      first_name: '',
      last_name: '',
      email: '',
      class_id: defaultClassId ?? classes[0]?.id ?? '',
      group_id: '',
      start_level: '',
      student_number: '',
      guardian_consent_attested: false,
    },
  })
  const classId = useWatch({ control: form.control, name: 'class_id' })
  const selected = classes.find((c) => c.id === classId)
  const create = useMutation({
    mutationFn: (v: Values) =>
      unwrap(
        api.POST('/api/v1/school/students', {
          body: {
            email: v.email,
            first_name: v.first_name,
            last_name: v.last_name,
            class_id: v.class_id,
            group_id: v.group_id || null,
            start_level: (v.start_level || null) as (typeof LEVELS)[number] | null,
            student_number: v.student_number || null,
            guardian_consent_attested: v.guardian_consent_attested,
          },
        }),
      ),
    onSuccess: async (data) => {
      toast.success(data.account === 'created' ? t('school.students.created') : t('school.students.linked'))
      form.reset({ ...form.getValues(), first_name: '', last_name: '', email: '', student_number: '' })
      onOpenChange(false)
      await refreshSchool(queryClient)
    },
  })
  const { errors } = form.formState
  const err = (e?: { message?: string }) => (e ? t(e.message ?? 'form.required') : undefined)

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={t('school.students.add')}
      description={t('school.students.addHelp')}
      footer={
        <>
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="add-student" loading={create.isPending} disabled={!classes.length}>
            {t('school.students.add')}
          </Button>
        </>
      }
    >
      {classes.length === 0 ? <Alert tone="info">{t('school.classes.noneActive')}</Alert> : null}
      <form id="add-student" noValidate onSubmit={form.handleSubmit((v) => create.mutate(v))} className="flex flex-col gap-4">
        {create.isError ? <Alert tone="error">{errorMessage(create.error, t)}</Alert> : null}
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label={t('school.person.firstName')} error={err(errors.first_name)} {...form.register('first_name')} />
          <TextField label={t('school.person.lastName')} error={err(errors.last_name)} {...form.register('last_name')} />
        </div>
        <TextField label={t('school.person.email')} type="email" hint={t('school.students.emailHint')} error={err(errors.email)} {...form.register('email')} />
        <SelectField label={t('school.students.class')} error={err(errors.class_id)} {...form.register('class_id')}>
          {classes.map((c) => (
            <option key={c.id} value={c.id}>
              {className(c)}
            </option>
          ))}
        </SelectField>
        <div className="grid gap-4 sm:grid-cols-2">
          <SelectField label={t('school.students.group')} {...form.register('group_id')} disabled={!selected?.groups.length}>
            <option value="">{t('school.students.noGroup')}</option>
            {selected?.groups.map((g) => (
              <option key={g.id} value={g.id}>
                {g.name}
              </option>
            ))}
          </SelectField>
          <SelectField label={t('school.students.startLevel')} {...form.register('start_level')}>
            <option value="">{t('school.students.classLevel', { level: selected?.cefr_level ?? '' })}</option>
            {LEVELS.map((l) => (
              <option key={l} value={l}>
                {l}
              </option>
            ))}
          </SelectField>
        </div>
        <TextField label={t('school.students.number')} optional {...form.register('student_number')} />
        <Checkbox label={t('school.students.consent')} {...form.register('guardian_consent_attested')} />
      </form>
    </Dialog>
  )
}
