import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'
import { AuthLayout } from '@/components/layout/auth-layout'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { TextField } from '@/components/ui/field'
import { api, unwrap } from '@/lib/api'
import { errorMessage } from '@/lib/errors'

export const Route = createFileRoute('/forgot-password')({ component: ForgotPasswordPage })

const schema = z.object({ email: z.email('form.invalidEmail') })
type Values = z.infer<typeof schema>

function ForgotPasswordPage() {
  const { t } = useTranslation()
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { email: '' } })
  const mutation = useMutation({
    mutationFn: (values: Values) => unwrap(api.POST('/api/v1/auth/forgot-password', { body: values })),
  })
  return (
    <AuthLayout title={t('auth.forgot.title')} intro={t('auth.forgot.intro')}>
      {mutation.isSuccess ? (
        <Alert tone="success">{t('auth.forgot.done')}</Alert>
      ) : (
        <form noValidate onSubmit={form.handleSubmit((v) => mutation.mutate(v))} className="flex flex-col gap-4">
          {mutation.isError ? <Alert tone="error">{errorMessage(mutation.error, t)}</Alert> : null}
          <TextField
            label={t('auth.forgot.email')}
            type="email"
            autoComplete="email"
            error={form.formState.errors.email && t(form.formState.errors.email.message ?? 'form.required')}
            {...form.register('email')}
          />
          <Button type="submit" size="lg" loading={mutation.isPending}>
            {t('auth.forgot.submit')}
          </Button>
        </form>
      )}
      <Link to="/login" className="text-primary text-sm font-medium underline-offset-4 hover:underline">
        {t('auth.forgot.back')}
      </Link>
    </AuthLayout>
  )
}
