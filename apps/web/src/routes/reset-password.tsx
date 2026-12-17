import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { createFileRoute, Link, useNavigate } from '@tanstack/react-router'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'
import { AuthLayout } from '@/components/layout/auth-layout'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { PasswordField } from '@/components/ui/field'
import { passwordPair } from '@/features/auth/password-pair'
import { api, ApiError, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'

export const Route = createFileRoute('/reset-password')({
  validateSearch: z.object({ token: z.string().optional().catch(undefined) }),
  component: ResetPasswordPage,
})

type Values = z.infer<typeof passwordPair>

function ResetPasswordPage() {
  const { t } = useTranslation()
  const { token } = Route.useSearch()
  const navigate = useNavigate()
  const form = useForm<Values>({ resolver: zodResolver(passwordPair), defaultValues: { password: '', confirm: '' } })
  const mutation = useMutation({
    mutationFn: (v: Values) =>
      unwrap(api.POST('/api/v1/auth/reset-password', { body: { token: token ?? '', new_password: v.password } })),
    onSuccess: () => navigate({ to: '/login', search: { notice: 'resetDone' } }),
  })
  const invalid = !token || (mutation.error instanceof ApiError && mutation.error.status === 410)
  const { errors } = form.formState
  return (
    <AuthLayout title={t('auth.reset.title')}>
      {invalid ? (
        <>
          <Alert tone="error">{t('auth.reset.invalid')}</Alert>
          <Link to="/forgot-password" className="text-primary text-sm font-medium underline-offset-4 hover:underline">
            {t('auth.forgot.submit')}
          </Link>
        </>
      ) : (
        <form noValidate onSubmit={form.handleSubmit((v) => mutation.mutate(v))} className="flex flex-col gap-4">
          {mutation.isError ? <Alert tone="error">{errorMessage(mutation.error, t)}</Alert> : null}
          <PasswordField
            label={t('auth.reset.password')}
            autoComplete="new-password"
            hint={t('form.passwordHint')}
            error={errors.password && t(errors.password.message ?? 'form.required')}
            {...form.register('password')}
          />
          <PasswordField
            label={t('auth.reset.confirm')}
            autoComplete="new-password"
            error={errors.confirm && t(errors.confirm.message ?? 'form.required')}
            {...form.register('confirm')}
          />
          <Button type="submit" size="lg" loading={mutation.isPending}>
            {t('auth.reset.submit')}
          </Button>
        </form>
      )}
    </AuthLayout>
  )
}
