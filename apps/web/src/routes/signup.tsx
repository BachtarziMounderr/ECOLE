import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { createFileRoute, Link, redirect } from '@tanstack/react-router'
import { useForm, useWatch } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'
import { AuthLayout } from '@/components/layout/auth-layout'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Checkbox, PasswordField, TextField } from '@/components/ui/field'
import { ageOn, MAJORITY_AGE as MAJORITY } from '@/features/auth/age'
import { homeFor, meQuery } from '@/features/auth/session'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'

export const Route = createFileRoute('/signup')({
  beforeLoad: async ({ context }) => {
    const me = await context.queryClient.ensureQueryData(meQuery)
    if (me) throw redirect({ to: homeFor(me) })
  },
  component: SignupPage,
})

const schema = z
  .object({
    first_name: z.string().trim().min(1, 'form.required').max(100),
    last_name: z.string().trim().min(1, 'form.required').max(100),
    email: z.email('form.invalidEmail'),
    username: z.string().trim().max(30).optional(),
    password: z.string().min(10, 'errors.password_too_short').max(128, 'errors.password_too_long'),
    confirm: z.string().min(1, 'form.required'),
    birth_date: z.string().min(1, 'form.required'),
    guardian_consent: z.boolean(),
    guardian_email: z.union([z.email('form.invalidEmail'), z.literal('')]).optional(),
    accept_terms: z.boolean().refine((v) => v, 'errors.terms_not_accepted'),
  })
  .refine((v) => v.password === v.confirm, { path: ['confirm'], message: 'form.passwordsDiffer' })
  .refine((v) => (ageOn(v.birth_date) ?? MAJORITY) >= MAJORITY || v.guardian_consent, {
    path: ['guardian_consent'],
    message: 'errors.guardian_consent_required',
  })
type Values = z.infer<typeof schema>

function SignupPage() {
  const { t } = useTranslation()
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      first_name: '',
      last_name: '',
      email: '',
      username: '',
      password: '',
      confirm: '',
      birth_date: '',
      guardian_consent: false,
      guardian_email: '',
      accept_terms: false,
    },
  })
  const mutation = useMutation({
    mutationFn: (v: Values) =>
      unwrap(
        api.POST('/api/v1/auth/signup', {
          body: {
            email: v.email,
            password: v.password,
            first_name: v.first_name,
            last_name: v.last_name,
            birth_date: v.birth_date,
            guardian_consent: v.guardian_consent,
            accept_terms: v.accept_terms,
            username: v.username || null,
            guardian_email: v.guardian_email || null,
          },
        }),
      ),
  })
  const resend = useMutation({
    mutationFn: () =>
      unwrap(api.POST('/api/v1/auth/verify-email/resend', { body: { email: form.getValues('email') } })),
    onSuccess: () => toast.success(t('auth.signup.resent')),
    onError: (err) => toast.error(errorMessage(err, t)),
  })
  const { errors } = form.formState
  const err = (e?: { message?: string }) => (e ? t(e.message ?? 'form.required') : undefined)
  const age = ageOn(useWatch({ control: form.control, name: 'birth_date' }))
  const minor = age !== null && age >= 0 && age < MAJORITY

  if (mutation.isSuccess) {
    return (
      <AuthLayout title={t('auth.signup.doneTitle')}>
        <Alert tone="success">{t('auth.signup.doneBody')}</Alert>
        <div className="flex flex-wrap gap-3">
          <Button variant="secondary" onClick={() => resend.mutate()} loading={resend.isPending}>
            {t('auth.signup.resend')}
          </Button>
          <Button asChild variant="ghost">
            <Link to="/login">{t('auth.forgot.back')}</Link>
          </Button>
        </div>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout title={t('auth.signup.title')} intro={t('auth.signup.intro')}>
      {mutation.isError ? <Alert tone="error">{errorMessage(mutation.error, t)}</Alert> : null}
      <form noValidate onSubmit={form.handleSubmit((v) => mutation.mutate(v))} className="flex flex-col gap-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label={t('auth.signup.firstName')} autoComplete="given-name" error={err(errors.first_name)} {...form.register('first_name')} />
          <TextField label={t('auth.signup.lastName')} autoComplete="family-name" error={err(errors.last_name)} {...form.register('last_name')} />
        </div>
        <TextField label={t('auth.signup.email')} type="email" autoComplete="email" error={err(errors.email)} {...form.register('email')} />
        <TextField
          label={t('auth.signup.username')}
          optional
          autoComplete="username"
          autoCapitalize="none"
          hint={t('auth.signup.usernameHint')}
          error={err(errors.username)}
          {...form.register('username')}
        />
        <PasswordField label={t('auth.signup.password')} autoComplete="new-password" hint={t('form.passwordHint')} error={err(errors.password)} {...form.register('password')} />
        <PasswordField label={t('auth.signup.confirm')} autoComplete="new-password" error={err(errors.confirm)} {...form.register('confirm')} />
        <TextField label={t('auth.signup.birthDate')} type="date" autoComplete="bday" error={err(errors.birth_date)} {...form.register('birth_date')} />
        {minor ? (
          <fieldset className="border-line flex flex-col gap-3 rounded-[var(--radius-md)] border p-4">
            <legend className="px-1 text-sm font-medium">{t('auth.signup.minorNotice')}</legend>
            <Checkbox label={t('auth.signup.guardianConsent')} error={err(errors.guardian_consent)} {...form.register('guardian_consent')} />
            <TextField label={t('auth.signup.guardianEmail')} optional type="email" error={err(errors.guardian_email)} {...form.register('guardian_email')} />
          </fieldset>
        ) : null}
        <Checkbox label={t('auth.signup.terms')} error={err(errors.accept_terms)} {...form.register('accept_terms')} />
        <a href="/privacy" target="_blank" rel="noopener" className="text-primary -mt-2 ms-8 text-sm font-medium underline-offset-4 hover:underline">
          {t('privacy.link')}
        </a>
        <Button type="submit" size="lg" loading={mutation.isPending}>
          {t('auth.signup.submit')}
        </Button>
      </form>
      <p className="text-muted text-sm">
        {t('auth.signup.haveAccount')}{' '}
        <Link to="/login" className="text-primary font-medium underline-offset-4 hover:underline">
          {t('auth.login.submit')}
        </Link>
      </p>
    </AuthLayout>
  )
}
