import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { createFileRoute, redirect, useNavigate } from '@tanstack/react-router'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'
import { AuthLayout } from '@/components/layout/auth-layout'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { PasswordField, TextField } from '@/components/ui/field'
import { homeFor, meQuery } from '@/features/auth/session'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'

/** §24: temporary credentials → personal password + confirmation of identity. */
export const Route = createFileRoute('/first-login')({
  beforeLoad: async ({ context }) => {
    const me = await context.queryClient.ensureQueryData(meQuery)
    if (!me) throw redirect({ to: '/login' })
    if (!me.must_change_password) throw redirect({ to: homeFor(me) })
    return { me }
  },
  component: FirstLoginPage,
})

const schema = z
  .object({
    first_name: z.string().trim().min(1, 'form.required').max(100),
    last_name: z.string().trim().min(1, 'form.required').max(100),
    password: z.string().min(10, 'errors.password_too_short').max(128, 'errors.password_too_long'),
    confirm: z.string().min(1, 'form.required'),
  })
  .refine((v) => v.password === v.confirm, { path: ['confirm'], message: 'form.passwordsDiffer' })
type Values = z.infer<typeof schema>

function FirstLoginPage() {
  const { t } = useTranslation()
  const { me } = Route.useRouteContext()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { first_name: me.first_name, last_name: me.last_name, password: '', confirm: '' },
  })
  const mutation = useMutation({
    mutationFn: (v: Values) =>
      unwrap(
        api.POST('/api/v1/auth/first-login/password', {
          body: { new_password: v.password, confirm: { first_name: v.first_name, last_name: v.last_name } },
        }),
      ),
    onSuccess: async (user) => {
      queryClient.setQueryData(meQuery.queryKey, user)
      await navigate({ to: homeFor(user) })
    },
  })
  const { errors } = form.formState
  const err = (e?: { message?: string }) => (e ? t(e.message ?? 'form.required') : undefined)
  return (
    <AuthLayout title={t('auth.firstLogin.title')} intro={t('auth.firstLogin.intro')}>
      {mutation.isError ? <Alert tone="error">{errorMessage(mutation.error, t)}</Alert> : null}
      <form noValidate onSubmit={form.handleSubmit((v) => mutation.mutate(v))} className="flex flex-col gap-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label={t('auth.firstLogin.firstName')} autoComplete="given-name" error={err(errors.first_name)} {...form.register('first_name')} />
          <TextField label={t('auth.firstLogin.lastName')} autoComplete="family-name" error={err(errors.last_name)} {...form.register('last_name')} />
        </div>
        <TextField label={t('auth.signup.email')} value={me.email} readOnly disabled />
        <PasswordField label={t('auth.firstLogin.password')} autoComplete="new-password" hint={t('form.passwordHint')} error={err(errors.password)} {...form.register('password')} />
        <PasswordField label={t('auth.firstLogin.confirm')} autoComplete="new-password" error={err(errors.confirm)} {...form.register('confirm')} />
        <Button type="submit" size="lg" loading={mutation.isPending}>
          {t('auth.firstLogin.submit')}
        </Button>
      </form>
    </AuthLayout>
  )
}
