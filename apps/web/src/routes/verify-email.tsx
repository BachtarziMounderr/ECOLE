import { useMutation } from '@tanstack/react-query'
import { createFileRoute, Link, useNavigate } from '@tanstack/react-router'
import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'
import { AuthLayout } from '@/components/layout/auth-layout'
import { Alert } from '@/components/ui/alert'
import { Spinner } from '@/components/ui/spinner'
import { api, unwrap } from '@/lib/api'

export const Route = createFileRoute('/verify-email')({
  validateSearch: z.object({ token: z.string().optional().catch(undefined) }),
  component: VerifyEmailPage,
})

function VerifyEmailPage() {
  const { t } = useTranslation()
  const { token } = Route.useSearch()
  const navigate = useNavigate()
  const mutation = useMutation({
    mutationFn: (value: string) => unwrap(api.POST('/api/v1/auth/verify-email', { body: { token: value } })),
    onSuccess: () => navigate({ to: '/login', search: { notice: 'verified' } }),
  })
  const started = useRef(false)
  useEffect(() => {
    // The token is single-use: fire exactly once, even under StrictMode double effects.
    if (token && !started.current) {
      started.current = true
      mutation.mutate(token)
    }
  }, [token, mutation])

  return (
    <AuthLayout title={t('auth.verify.title')}>
      {!token ? <Alert tone="error">{t('auth.verify.missing')}</Alert> : null}
      {token && !mutation.isError ? (
        <p role="status" className="text-muted flex items-center gap-3">
          <Spinner /> {t('auth.verify.pending')}
        </p>
      ) : null}
      {mutation.isError ? <Alert tone="error">{t('auth.verify.invalid')}</Alert> : null}
      <Link to="/login" className="text-primary text-sm font-medium underline-offset-4 hover:underline">
        {t('auth.forgot.back')}
      </Link>
    </AuthLayout>
  )
}
