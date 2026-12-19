import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { createFileRoute, Link, redirect, useNavigate } from '@tanstack/react-router'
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

const NOTICES = ['verified', 'resetDone', 'loggedOut', 'accountDeleted'] as const

export const Route = createFileRoute('/login')({
  validateSearch: z.object({ notice: z.enum(NOTICES).optional().catch(undefined) }),
  beforeLoad: async ({ context }) => {
    const me = await context.queryClient.ensureQueryData(meQuery)
    if (me) throw redirect({ to: homeFor(me) })
  },
  component: LoginPage,
})

const schema = z.object({
  login: z.string().trim().min(1, 'form.required'),
  password: z.string().min(1, 'form.required'),
})
type Values = z.infer<typeof schema>

function LoginPage() {
  const { t } = useTranslation()
  const { notice } = Route.useSearch()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { login: '', password: '' } })
  const mutation = useMutation({
    mutationFn: (values: Values) => unwrap(api.POST('/api/v1/auth/login', { body: values })),
    onSuccess: async (result) => {
      if (result.mfa_required) {
        await navigate({ to: '/mfa', search: { setup: result.mfa_setup_required } })
        return
      }
      if (result.user) {
        queryClient.setQueryData(meQuery.queryKey, result.user)
        await navigate({ to: homeFor(result.user) })
      }
    },
  })
  const { errors } = form.formState

  return (
    <AuthLayout title={t('auth.login.title')} intro={t('auth.login.intro')}>
      {notice ? <Alert tone="success">{t(`auth.login.${notice}`)}</Alert> : null}
      {mutation.isError ? <Alert tone="error">{errorMessage(mutation.error, t)}</Alert> : null}
      <form noValidate onSubmit={form.handleSubmit((v) => mutation.mutate(v))} className="flex flex-col gap-4">
        <TextField
          label={t('auth.login.login')}
          autoComplete="username"
          autoCapitalize="none"
          spellCheck={false}
          error={errors.login && t(errors.login.message ?? 'form.required')}
          {...form.register('login')}
        />
        <PasswordField
          label={t('auth.login.password')}
          autoComplete="current-password"
          error={errors.password && t(errors.password.message ?? 'form.required')}
          {...form.register('password')}
        />
        <div className="flex justify-end">
          <Link to="/forgot-password" className="text-primary text-sm font-medium underline-offset-4 hover:underline">
            {t('auth.login.forgot')}
          </Link>
        </div>
        <Button type="submit" size="lg" loading={mutation.isPending}>
          {t('auth.login.submit')}
        </Button>
      </form>
      <p className="text-muted text-sm">
        {t('auth.login.noAccount')}{' '}
        <Link to="/signup" className="text-primary font-medium underline-offset-4 hover:underline">
          {t('auth.login.signup')}
        </Link>
      </p>
      <p className="text-muted text-sm">
        <Link to="/privacy" className="underline-offset-4 hover:underline">
          {t('privacy.title')}
        </Link>
      </p>
    </AuthLayout>
  )
}
